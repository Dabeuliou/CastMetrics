local _, ns = ...

local TooltipStats = {}
ns.TooltipStats = TooltipStats

local function GetEfficiencyLabels(isHeal, powerType)
	local L = ns.L
	local prefix = isHeal and "H" or "D"
	if Enum and Enum.PowerType then
		if powerType == Enum.PowerType.Mana then
			return prefix .. "PM", L["RES_MANA"]
		elseif powerType == Enum.PowerType.Rage then
			return prefix .. "PR", L["RES_RAGE"]
		elseif powerType == Enum.PowerType.Energy then
			return prefix .. "PE", L["RES_ENERGY"]
		elseif powerType == Enum.PowerType.Focus then
			return prefix .. "PF", L["RES_FOCUS"]
		end
	end
	return prefix .. "PR", L["RES_GENERIC"]
end

local HEADER_TEXT = "|cff00ccffCastMetrics|r"
local renderedTooltips = setmetatable({}, { __mode = "k" })
local tooltipContext = setmetatable({}, { __mode = "k" })
local isRefreshingTooltip = false

local function GetSafeNumLines(tooltip)
	if not tooltip or not tooltip.NumLines then
		return nil
	end
	local numLines = tooltip:NumLines()
	if type(numLines) == "number" and not ns.IsSecret(numLines) then
		return numLines
	end
	return nil
end

local function ResetTooltipRendered(tooltip)
	if tooltip then
		renderedTooltips[tooltip] = nil
	end
end

local function ClearTooltipContext(tooltip)
	if tooltip then
		renderedTooltips[tooltip] = nil
		tooltipContext[tooltip] = nil
	end
end

local function MarkTooltipRendered(tooltip)
	if not tooltip then
		return
	end
	local numLines = GetSafeNumLines(tooltip)
	renderedTooltips[tooltip] = (numLines and numLines > 0) and numLines or true
end

local function IsTooltipModifierSatisfied(mod)
	if not mod or mod == "" or mod == "ALWAYS" then
		return true
	end
	if mod:find("SHIFT", 1, true) and not (IsShiftKeyDown and IsShiftKeyDown()) then
		return false
	end
	if mod:find("CTRL", 1, true) and not (IsControlKeyDown and IsControlKeyDown()) then
		return false
	end
	if mod:find("ALT", 1, true) and not (IsAltKeyDown and IsAltKeyDown()) then
		return false
	end
	return true
end

local function HasStatsHeader(tooltip)
	local safeNumLines = GetSafeNumLines(tooltip)
	local state = tooltip and renderedTooltips[tooltip] or nil
	if type(state) == "number" and safeNumLines then
		if safeNumLines >= state then
			return true
		end
		renderedTooltips[tooltip] = nil
	elseif state == true then
		return true
	end

	local name = tooltip and tooltip.GetName and tooltip:GetName() or nil
	if not name or not safeNumLines or safeNumLines <= 0 then
		return false
	end

	for i = 1, safeNumLines do
		local lineFS = _G[name .. "TextLeft" .. i]
		if lineFS and lineFS.GetText then
			local text = lineFS:GetText()
			if text and not ns.IsSecret(text) and (text == HEADER_TEXT or text == "CastMetrics") then
				return true
			end
		end
	end
	return false
end

local function ResolveTooltipSpellID(data)
	local rawID = (data.id and not ns.IsSecret(data.id)) and data.id or nil
	if not rawID then
		return nil
	end

	if Enum and Enum.TooltipDataType and data.type == Enum.TooltipDataType.Macro and GetMacroSpell then
		local macroSpellID = GetMacroSpell(rawID)
		if macroSpellID and not ns.IsSecret(macroSpellID) then
			return macroSpellID
		end
		return nil
	end

	return rawID
end

local function TryReadCrit(fn, arg)
	if not fn then
		return nil
	end
	local ok, val
	if arg ~= nil then
		ok, val = pcall(fn, arg)
	else
		ok, val = pcall(fn)
	end
	if ok and type(val) == "number" and not ns.IsSecret(val) and val >= 0 and val <= 100 then
		return val
	end
	return nil
end

local function GetPlayerCritInfo(school, isHeal, powerType)
	local isPhysical = (school == 1)
	if not isPhysical and not isHeal and not school and Enum and Enum.PowerType then
		isPhysical = (
			powerType == Enum.PowerType.Rage
			or powerType == Enum.PowerType.Energy
			or powerType == Enum.PowerType.Focus
		)
	end

	-- Sur Retail, tous les sorts et soins ont un multiplicateur critique de base de 2.0 (1.5 en Classic/Forever)
	local critMult = (ns.IS_RETAIL or isPhysical) and 2.0 or 1.5
	local critPct = nil

	if isPhysical or ns.IS_RETAIL then
		if Enum and Enum.PowerType and powerType == Enum.PowerType.Focus and GetRangedCritChance then
			critPct = TryReadCrit(GetRangedCritChance)
		end
		if not critPct then
			critPct = TryReadCrit(GetCritChance)
		end
	else
		if GetSpellCritChance then
			if school and school >= 2 and school <= 7 then
				critPct = TryReadCrit(GetSpellCritChance, school)
			end
			if not critPct then
				critPct = TryReadCrit(GetSpellCritChance, 2) or TryReadCrit(GetSpellCritChance)
			end
		end
		if not critPct then
			critPct = TryReadCrit(GetCritChance)
		end
	end

	return critPct, critMult
end

local function GetEffectiveGCD(isEnergy)
	local baseGcd = isEnergy and 1.0 or 1.5
	if ns.IS_RETAIL and not isEnergy and GetHaste then
		local ok, haste = pcall(GetHaste)
		if ok and type(haste) == "number" and not ns.IsSecret(haste) and haste > 0 then
			return math.max(0.75, baseGcd / (1 + haste / 100))
		end
	end
	return baseGcd
end

-- Calcule toutes les métriques dérivées (moyenne pondérée crit, DPM/HPM, DPS/HPS) pour un sort parsé.
-- Partagé entre le tooltip (TooltipStats) et les boutons d'action (ButtonOverlay).
function TooltipStats.ComputeMetrics(parsed, spellID)
	if not parsed then
		return nil
	end

	local L = ns.L
	local isHeal = (parsed.kind == "heal")
	local kindWord = isHeal and L["WORD_HEALING"] or L["WORD_DAMAGE"]
	local directAvg = (parsed.directMin + parsed.directMax) / 2
	local dotAvg = (parsed.dotMin + parsed.dotMax) / 2
	local cost, powerType = ns.ManaCalc.GetSpellResourceCost(spellID)
	local canCrit = (parsed.canCrit ~= false)
	local critPct, critMult = nil, 1.0
	if canCrit then
		critPct, critMult = GetPlayerCritInfo(parsed.school, isHeal, powerType)
	end

	local critFactor = (canCrit and critPct) and (1 + (critPct / 100) * (critMult - 1)) or 1
	local weightedDirect = (directAvg > 0) and (directAvg * critFactor) or 0
	local weightedDot = (dotAvg > 0) and (ns.IS_RETAIL and (dotAvg * critFactor) or dotAvg) or 0
	local weightedAvg = (weightedDirect + weightedDot > 0) and (weightedDirect + weightedDot) or parsed.avg

	local critDirect = (canCrit and directAvg > 0) and (directAvg * critMult) or nil
	local critTick = (canCrit and directAvg == 0 and parsed.ticks and parsed.ticks > 1 and dotAvg > 0)
			and ((dotAvg / parsed.ticks) * critMult)
		or nil

	local dpm, effCode, resName
	if cost and cost > 0 and powerType ~= nil then
		dpm = weightedAvg / cost
		effCode, resName = GetEfficiencyLabels(isHeal, powerType)
	end

	local spellInfo = (spellID and C_Spell and C_Spell.GetSpellInfo) and C_Spell.GetSpellInfo(spellID) or nil
	local castMs = (spellInfo and not ns.IsSecret(spellInfo.castTime)) and spellInfo.castTime or 0
	local castSec = (castMs or 0) / 1000
	local isEnergy = (Enum and Enum.PowerType and powerType == Enum.PowerType.Energy)
	local gcd = GetEffectiveGCD(isEnergy)
	local effectiveSec = math.max(castSec, gcd)
	local perSecCode = isHeal and "HPS" or "DPS"
	local execTag = (castSec > gcd) and string.format(L["TAG_CAST"], castSec) or string.format(L["TAG_GCD"], gcd)

	local cooldownSec = (parsed.cooldown and parsed.cooldown > 0) and parsed.cooldown or nil
	if not cooldownSec and spellID then
		if C_Spell and C_Spell.GetSpellCharges then
			local ok, chargeInfo = pcall(C_Spell.GetSpellCharges, spellID)
			if ok and chargeInfo and not ns.IsSecret(chargeInfo) and chargeInfo.cooldownDuration and not ns.IsSecret(chargeInfo.cooldownDuration) and chargeInfo.cooldownDuration > 0 then
				cooldownSec = chargeInfo.cooldownDuration
			end
		end
		if not cooldownSec and GetSpellBaseCooldown then
			local ok, cdMs = pcall(GetSpellBaseCooldown, spellID)
			if ok and type(cdMs) == "number" and not ns.IsSecret(cdMs) and cdMs > 0 then
				cooldownSec = cdMs / 1000
			end
		end
	end

	local hasCooldown = (cooldownSec ~= nil and cooldownSec > effectiveSec + 0.05)
	local isPurePeriodic = (directAvg == 0 and dotAvg > 0 and parsed.duration and parsed.duration > 0)
	local sustainedSec = hasCooldown and math.max(effectiveSec, cooldownSec) or effectiveSec

	local cdText
	if hasCooldown then
		if cooldownSec >= 60 then
			cdText = string.format("%.2gm", cooldownSec / 60)
		else
			cdText = string.format("%.2gs", cooldownSec)
		end
	end

	local castTag = hasCooldown and string.format(L["TAG_CD"], cdText) or execTag
	local dps = weightedAvg / sustainedSec
	local execDps = (isPurePeriodic and not hasCooldown) and (weightedAvg / effectiveSec) or nil
	local dotDps = (weightedDot > 0 and parsed.duration and parsed.duration > 0) and (weightedDot / parsed.duration) or nil

	return {
		isHeal = isHeal,
		kindWord = kindWord,
		avg = parsed.avg,
		directAvg = directAvg,
		dotAvg = dotAvg,
		critPct = critPct,
		critMult = critMult,
		critDirect = critDirect,
		critTick = critTick,
		weightedAvg = weightedAvg,
		cost = cost,
		powerType = powerType,
		dpm = dpm,
		effCode = effCode,
		resName = resName,
		dps = dps,
		perSecCode = perSecCode,
		castTag = castTag,
		execTag = execTag,
		execDps = execDps,
		hasCooldown = hasCooldown,
		isPurePeriodic = isPurePeriodic,
		dotDps = dotDps,
	}
end

local function RenderStatsToTooltip(tooltip, parsed, spellID)
	local m = TooltipStats.ComputeMetrics(parsed, spellID)
	if not m then
		return
	end

	local lr, lg, lb = 0.85, 0.85, 0.85
	local vr, vg, vb = m.isHeal and 0.35 or 1, m.isHeal and 1 or 0.82, m.isHeal and 0.5 or 0.2

	tooltip:AddLine(" ")
	tooltip:AddLine(HEADER_TEXT)

	local L = ns.L
	-- 1. Moyenne totale + décomposition Direct / Périodique si applicable
	local cpTag = parsed.activeComboPoints
			and string.format(
				parsed.activeComboPoints > 1 and L["COMBO_PT_PLURAL"] or L["COMBO_PT_SINGULAR"],
				parsed.activeComboPoints
			)
		or ""
	if m.directAvg > 0 and m.dotAvg > 0 then
		tooltip:AddDoubleLine(string.format(L["TT_TOTAL_AVG"], m.kindWord, cpTag), string.format("%.1f", m.avg), lr, lg, lb, vr, vg, vb)
		local durText = parsed.duration and string.format(" (%gs)", parsed.duration) or ""
		tooltip:AddDoubleLine(
			L["TT_DIRECT_PERIODIC"],
			string.format("%.1f + %.1f%s", m.directAvg, m.dotAvg, durText),
			0.65, 0.65, 0.65, 0.9, 0.9, 0.9
		)
	elseif m.dotAvg > 0 and parsed.duration then
		tooltip:AddDoubleLine(
			string.format(L["TT_TOTAL_DURATION"], m.kindWord, parsed.duration, cpTag),
			string.format("%.1f", m.avg),
			lr, lg, lb, vr, vg, vb
		)
	else
		tooltip:AddDoubleLine(string.format(L["TT_AVERAGE"], m.kindWord, cpTag), string.format("%.1f", m.avg), lr, lg, lb, vr, vg, vb)
	end

	-- 2. Coup critique (coup direct ou par tick) et moyenne pondérée avec le % de critique réel
	if m.critDirect or m.critTick or m.critPct then
		local critTag = m.critPct and string.format("×%.1f | %.1f%%", m.critMult, m.critPct) or string.format("×%.1f", m.critMult)
		if m.critDirect then
			tooltip:AddDoubleLine(string.format(L["TT_CRIT"], critTag), string.format("%.1f", m.critDirect), lr, lg, lb, 1, 0.95, 0.55)
		elseif m.critTick then
			tooltip:AddDoubleLine(string.format(L["TT_CRIT_TICK"], critTag), string.format("%.1f", m.critTick), lr, lg, lb, 1, 0.95, 0.55)
		end

		if m.critPct then
			tooltip:AddDoubleLine(string.format(L["TT_WEIGHTED_AVG_PCT"], m.critPct), string.format("%.1f", m.weightedAvg), lr, lg, lb, vr, vg, vb)
		end
	end

	-- 3. Efficacité par ressource (DPM / HPM / DPR / DPE) et DPS / HPS (pondérés si crit connu)
	if m.dpm then
		tooltip:AddDoubleLine(
			string.format("%s (%s / %s)", m.effCode, m.kindWord, m.resName),
			string.format("%.2f", m.dpm),
			lr, lg, lb, 0.4, 0.85, 1
		)
	end

	if m.isPurePeriodic and not m.hasCooldown and m.dotDps and parsed.duration then
		tooltip:AddDoubleLine(
			string.format(L["TT_PERIODIC_DPS"], m.perSecCode, parsed.duration),
			string.format(L["TT_PER_SEC_VALUE"], m.dotDps),
			lr, lg, lb, 0.85, 0.7, 0.4
		)
		if m.execDps then
			tooltip:AddDoubleLine(
				string.format(L["TT_PER_GCD"], m.perSecCode, m.execTag),
				string.format(L["TT_PER_SEC_VALUE"], m.execDps),
				lr, lg, lb, 1, 0.65, 0.25
			)
		end
	else
		tooltip:AddDoubleLine(
			string.format("%s (%s)", m.perSecCode, m.castTag),
			string.format(L["TT_PER_SEC_VALUE"], m.dps),
			lr, lg, lb, 1, 0.65, 0.25
		)

		if m.dotDps and parsed.duration then
			tooltip:AddDoubleLine(
				string.format(L["TT_PERIODIC_DPS"], m.perSecCode, parsed.duration),
				string.format(L["TT_PER_SEC_VALUE"], m.dotDps),
				lr, lg, lb, 0.85, 0.7, 0.4
			)
		end
	end

	-- 4. Lancers restants (uniquement si UnitPower est lisible directement)
	if m.cost and m.cost > 0 and m.powerType ~= nil then
		local currentPower = UnitPower("player", m.powerType)
		if currentPower and not ns.IsSecret(currentPower) then
			local casts = math.floor(currentPower / m.cost)
			tooltip:AddDoubleLine(
				L["TT_REMAINING_CASTS"],
				string.format("%d (%d / %d)", casts, currentPower, m.cost),
				lr, lg, lb, 0.4, 0.85, 1
			)
		end
	end

	tooltip:Show()
	MarkTooltipRendered(tooltip)
end

local function AppendSpellStats(tooltip, data)
	local db = CastMetricsDB
	if not db or not db.showTooltipStats then
		return
	end

	if tooltip ~= GameTooltip or (tooltip.IsForbidden and tooltip:IsForbidden()) then
		return
	end

	if not data or ns.IsSecret(data) or not data.lines or ns.IsSecret(data.lines) then
		return
	end

	local spellID = ResolveTooltipSpellID(data)
	if not tooltipContext[tooltip] or tooltipContext[tooltip].kind ~= "action" then
		tooltipContext[tooltip] = { kind = "data", spellID = spellID }
	end

	if not IsTooltipModifierSatisfied(db.tooltipModifier) then
		return
	end

	if HasStatsHeader(tooltip) then
		return
	end

	local parsed = ns.TooltipParser.ParseLines(data.lines)
	if not parsed then
		return
	end

	RenderStatsToTooltip(tooltip, parsed, spellID)
end

-- Fallback pour les boutons d'action dont le tooltip ne passe pas par TooltipDataType.Spell/Macro
-- (ex: barre de véhicule / OverrideActionBar sur Retail 12.1.x où tooltipData.id peut être secret)
local function AppendActionStats(tooltip, slot)
	local db = CastMetricsDB
	if not db or not db.showTooltipStats then
		return
	end

	if tooltip ~= GameTooltip or (tooltip.IsForbidden and tooltip:IsForbidden()) then
		return
	end

	if not slot or ns.IsSecret(slot) or type(slot) ~= "number" then
		return
	end

	tooltipContext[tooltip] = { kind = "action", slot = slot }

	if not IsTooltipModifierSatisfied(db.tooltipModifier) then
		return
	end

	if HasStatsHeader(tooltip) then
		return
	end

	local parsed, tooltipSpellID = ns.TooltipParser.GetActionValues(slot)
	if not parsed then
		return
	end

	local spellID = (ns.ManaCalc and ns.ManaCalc.ResolveSpellID)
			and ns.ManaCalc.ResolveSpellID(slot, tooltipSpellID)
		or tooltipSpellID
	RenderStatsToTooltip(tooltip, parsed, spellID)
end

function TooltipStats.OnModifierStateChanged()
	if isRefreshingTooltip then
		return
	end

	local db = CastMetricsDB
	if not db or not db.showTooltipStats then
		return
	end
	if not db.tooltipModifier or db.tooltipModifier == "" or db.tooltipModifier == "ALWAYS" then
		return
	end
	if not GameTooltip or not GameTooltip:IsShown() or (GameTooltip.IsForbidden and GameTooltip:IsForbidden()) then
		return
	end

	local ctx = tooltipContext[GameTooltip]
	if not ctx then
		return
	end

	local shouldShow = IsTooltipModifierSatisfied(db.tooltipModifier)
	local isShown = (renderedTooltips[GameTooltip] ~= nil)
	if shouldShow == isShown then
		return
	end

	isRefreshingTooltip = true
	if ctx.kind == "action" and ctx.slot and GameTooltip.SetAction then
		pcall(GameTooltip.SetAction, GameTooltip, ctx.slot)
	elseif GameTooltip.RefreshData then
		pcall(GameTooltip.RefreshData, GameTooltip)
	elseif ctx.spellID and GameTooltip.SetSpellByID then
		pcall(GameTooltip.SetSpellByID, GameTooltip, ctx.spellID)
	end
	isRefreshingTooltip = false
end

if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
	if Enum.TooltipDataType.Spell then
		TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Spell, AppendSpellStats)
	end
	if Enum.TooltipDataType.Macro then
		TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Macro, AppendSpellStats)
	end
	if Enum.TooltipDataType.PetAction then
		TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.PetAction, AppendSpellStats)
	end
end

if GameTooltip then
	if GameTooltip.ClearLines then
		hooksecurefunc(GameTooltip, "ClearLines", ResetTooltipRendered)
	end
	if GameTooltip.SetOwner then
		hooksecurefunc(GameTooltip, "SetOwner", ClearTooltipContext)
	end
	GameTooltip:HookScript("OnHide", ClearTooltipContext)
	if GameTooltip.HasScript and GameTooltip:HasScript("OnTooltipCleared") then
		GameTooltip:HookScript("OnTooltipCleared", ResetTooltipRendered)
	end
	if GameTooltip.SetAction then
		hooksecurefunc(GameTooltip, "SetAction", AppendActionStats)
	end
end
