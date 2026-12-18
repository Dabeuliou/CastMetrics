-- En Lua dans WoW, chaque fichier listé dans le .toc reçoit en arguments (...) :
--   1) le nom du dossier de l'addon (addonName)
--   2) une table partagée privée entre tous les fichiers de l'addon (ns = namespace)
local addonName, ns = ...

-- Valeurs par défaut de la configuration sauvegardée (SavedVariables)
local DEFAULT_DB = {
	showDamage = true,
	centerStat = "avg", -- "avg", "weighted", "range", "crit", "dpm", "dps", "casts"
	centerFontSize = 11,
	hideOnCooldown = true,
	showCasts = true,
	castsFontSize = 10,
	castsThreshold = 0, -- 0 = toujours afficher, >0 = afficher si lancers <= seuil
	showTooltipStats = true,
	tooltipModifier = "ALWAYS", -- "ALWAYS", "SHIFT", "CTRL", "ALT", "SHIFT-CTRL", "SHIFT-ALT", "CTRL-ALT", "SHIFT-CTRL-ALT"
	compactNumbers = true, -- ex: 1450 -> 1.4k
	previewSpellID = 0, -- 0 = sélection automatique du premier sort trouvé sur les barres
}

-- Détection Retail (Mainline) vs WoW Forever / Classic+ (multiplicateurs critiques, DoTs, Hâte)
ns.IS_RETAIL = (WOW_PROJECT_ID ~= nil and WOW_PROJECT_MAINLINE ~= nil and WOW_PROJECT_ID == WOW_PROJECT_MAINLINE)
ns.VERSION = (C_AddOns and C_AddOns.GetAddOnMetadata and C_AddOns.GetAddOnMetadata(addonName, "Version"))
	or (GetAddOnMetadata and GetAddOnMetadata(addonName, "Version"))
	or "dev"

-- Vérifie si une valeur est protégée ("secret value") par le client moderne (Retail 12.x / Forever 16001)
function ns.IsSecret(value)
	return issecretvalue and issecretvalue(value) or false
end

-- Formate un nombre pour qu'il reste lisible sur un petit bouton d'action
function ns.FormatNumber(value)
	if not value or ns.IsSecret(value) then
		return ""
	end

	local db = CastMetricsDB
	if db and db.compactNumbers and value >= 1000 then
		return string.format("%.1fk", value / 1000)
	end

	return tostring(math.floor(value + 0.5))
end

-- Copie récursivement ou simplement les clés manquantes depuis src vers dst
local function ApplyDefaults(dst, src)
	for key, defaultValue in pairs(src) do
		if dst[key] == nil then
			dst[key] = defaultValue
		end
	end
end

local function PrintHelp()
	local L = ns.L
	print("|cff00ccff[CastMetrics]|r " .. L["HELP_HEADER"])
	print("  |cffffd100/cm config|r - " .. L["HELP_CONFIG"])
	print("  |cffffd100/cm dmg|r - " .. L["HELP_DMG"])
	print("  |cffffd100/cm casts|r - " .. L["HELP_CASTS"])
	print("  |cffffd100/cm tooltip|r - " .. L["HELP_TOOLTIP"])
	print("  |cffffd100/cm mode|r - " .. L["HELP_MODE"])
	print("  |cffffd100/cm compact|r - " .. L["HELP_COMPACT"])
	print("  |cffffd100/cm debug [slot]|r - " .. L["HELP_DEBUG"])
end

local function GetHoveredAction()
	-- Client moderne : GetMouseFoci() renvoie une liste de frames sous le curseur (y compris Bartender4 / ElvUI)
	if GetMouseFoci then
		local foci = GetMouseFoci()
		if foci then
			for _, frame in ipairs(foci) do
				if ns.GetButtonAction then
					local kind, value = ns.GetButtonAction(frame)
					if kind then
						return kind, value
					end
				elseif frame.action and type(frame.action) == "number" and not ns.IsSecret(frame.action) then
					return "action", frame.action
				end
			end
		end
	elseif GetMouseFocus then
		local frame = GetMouseFocus()
		if frame then
			if ns.GetButtonAction then
				local kind, value = ns.GetButtonAction(frame)
				if kind then
					return kind, value
				end
			elseif frame.action and type(frame.action) == "number" and not ns.IsSecret(frame.action) then
				return "action", frame.action
			end
		end
	end
	return "action", 1
end

local function RunDebug(slotArg)
	local actionKind, actionValue
	local explicitSlot = tonumber(slotArg)
	if explicitSlot then
		actionKind, actionValue = "action", explicitSlot
	else
		actionKind, actionValue = GetHoveredAction()
	end

	local L = ns.L
	print(string.format("|cff00ccff[CastMetrics v%s Debug]|r " .. L["DEBUG_HEADER"], tostring(ns.VERSION), tostring(actionKind), tostring(actionValue), tostring(ns.IS_RETAIL), tostring(ns.LOCALE)))

	if actionKind == "action" then
		if not HasAction(actionValue) then
			print("  " .. L["DEBUG_EMPTY_SLOT"])
			return
		end

		local actionType, id = GetActionInfo(actionValue)
		print(string.format("  GetActionInfo: type=%s, id=%s", tostring(actionType), tostring(id)))
	end

	local tooltipData = (actionKind == "action")
			and (C_TooltipInfo and C_TooltipInfo.GetAction(actionValue))
		or (C_TooltipInfo and C_TooltipInfo.GetSpellByID and C_TooltipInfo.GetSpellByID(actionValue))
	if tooltipData and not ns.IsSecret(tooltipData) and tooltipData.lines and not ns.IsSecret(tooltipData.lines) then
		local ttype = (tooltipData.type ~= nil and not ns.IsSecret(tooltipData.type)) and tostring(tooltipData.type) or "<secret>"
		local tid = (tooltipData.id and not ns.IsSecret(tooltipData.id)) and tostring(tooltipData.id) or "<secret>"
		print(string.format("  tooltipData.type=%s, id=%s, lines=%d", ttype, tid, #tooltipData.lines))
		for i, line in ipairs(tooltipData.lines) do
			if line and not ns.IsSecret(line) then
				local left = (line.leftText and not ns.IsSecret(line.leftText)) and line.leftText or "<secret>"
				local right = (line.rightText and not ns.IsSecret(line.rightText)) and line.rightText or ""
				local escapedLeft = left:gsub("|", "||")
				print(string.format("  [%d] %s | %s", i, escapedLeft, right:gsub("|", "||")))
			end
		end
	else
		print("  " .. L["DEBUG_NO_TOOLTIP"])
	end

	local parsed, spellID
	if actionKind == "action" then
		parsed, spellID = ns.TooltipParser.GetActionValues(actionValue)
	else
		parsed, spellID = ns.TooltipParser.GetSpellValues(actionValue)
		spellID = spellID or actionValue
	end
	if parsed then
		local comboInfo = parsed.activeComboPoints
				and string.format(", combo=%d/%d", parsed.activeComboPoints, parsed.comboMaxTier or parsed.activeComboPoints)
			or ""
		print(string.format(
			"  Parser -> kind=%s, min=%d, max=%d, avg=%d (direct=%d, dot=%d)%s",
			parsed.kind,
			parsed.min,
			parsed.max,
			parsed.avg,
			parsed.directMin or 0,
			parsed.dotMin or 0,
			comboInfo
		))
	else
		print("  " .. L["DEBUG_NO_PARSER_MATCH"])
		if tooltipData and not ns.IsSecret(tooltipData) and tooltipData.lines and not ns.IsSecret(tooltipData.lines) then
			for i, line in ipairs(tooltipData.lines) do
				if line and not ns.IsSecret(line) and line.leftText and not ns.IsSecret(line.leftText) and line.leftText:find("%d") then
					local norm = ns.TooltipParser.NormalizeText and ns.TooltipParser.NormalizeText(line.leftText) or line.leftText
					local bytes = {}
					for b = 1, math.min(#norm, 120) do
						local c = norm:byte(b)
						if c < 32 or c > 126 then
							table.insert(bytes, string.format("\\x%02X", c))
						else
							table.insert(bytes, norm:sub(b, b))
						end
					end
					print(string.format("  [bytes %d] %s", i, table.concat(bytes)))
				end
			end
		end
	end

	local resolvedID = spellID
	if actionKind == "action" and ns.ManaCalc and ns.ManaCalc.ResolveSpellID then
		resolvedID = ns.ManaCalc.ResolveSpellID(actionValue, spellID) or spellID
	end
	local casts, cost, powerType, isSecret
	if actionKind == "action" then
		casts, cost, powerType, isSecret = ns.ManaCalc.GetRemainingCasts(actionValue, spellID)
	else
		casts, cost, powerType, isSecret = ns.ManaCalc.GetRemainingCastsForSpell(resolvedID)
	end
	local castsStr = isSecret and (casts ~= nil and "<secret-curve>" or "nil") or tostring(casts)
	print(string.format(
		"  ManaCalc -> spellID=%s, cost=%s, powerType=%s, casts=%s, secret=%s",
		tostring(resolvedID),
		tostring(cost),
		tostring(powerType),
		castsStr,
		tostring(isSecret)
	))
	local db = CastMetricsDB
	if db then
		print(string.format("  Options -> showDamage=%s, showCasts=%s, hideOnCooldown=%s, centerStat=%s, tooltipModifier=%s", tostring(db.showDamage), tostring(db.showCasts), tostring(db.hideOnCooldown), tostring(db.centerStat), tostring(db.tooltipModifier)))
	end
end

function ns.SetCenterStat(value)
	local db = CastMetricsDB
	if not db then
		return
	end

	db.centerStat = value
	if value == "casts" then
		if db.showCasts then
			db._savedShowCasts = true
			db.showCasts = false
		end
	elseif db._savedShowCasts ~= nil then
		db.showCasts = db._savedShowCasts
		db._savedShowCasts = nil
	end
end

-- Gestionnaire des commandes slash (/cm ou /castmetrics)
SLASH_CASTMETRICS1 = "/cm"
SLASH_CASTMETRICS2 = "/castmetrics"

SlashCmdList["CASTMETRICS"] = function(msg)
	-- string.match avec %S+ extrait les mots séparés par des espaces
	local cmd, arg = msg:lower():match("^%s*(%S+)%s*(.-)%s*$")
	local db = CastMetricsDB
	local L = ns.L

	if cmd == "config" or cmd == "options" then
		if ns.OpenOptions then
			ns.OpenOptions()
		end
	elseif cmd == "dmg" then
		db.showDamage = not db.showDamage
		if ns.SyncCooldownTicker then
			ns.SyncCooldownTicker()
		end
		print("|cff00ccff[CastMetrics]|r " .. string.format(L["CMD_CENTER_STAT"], db.showDamage and L["STATE_ON"] or L["STATE_OFF"]))
		ns.RequestUpdate(false)
	elseif cmd == "casts" then
		db.showCasts = not db.showCasts
		print("|cff00ccff[CastMetrics]|r " .. string.format(L["CMD_CASTS"], db.showCasts and L["STATE_ON"] or L["STATE_OFF"]))
		ns.RequestUpdate(true)
	elseif cmd == "tooltip" then
		local validModifiers = {
			ALWAYS = true,
			SHIFT = true,
			CTRL = true,
			ALT = true,
			["SHIFT-CTRL"] = true,
			["SHIFT-ALT"] = true,
			["CTRL-ALT"] = true,
			["SHIFT-CTRL-ALT"] = true,
		}
		local upperArg = arg and arg ~= "" and arg:upper() or nil
		if upperArg and validModifiers[upperArg] then
			db.tooltipModifier = upperArg
			db.showTooltipStats = true
			print("|cff00ccff[CastMetrics]|r " .. string.format(L["CMD_TOOLTIP_MOD"], L["OPT_MOD_" .. upperArg:gsub("%-", "_")] or upperArg))
		else
			db.showTooltipStats = not db.showTooltipStats
			print("|cff00ccff[CastMetrics]|r " .. string.format(L["CMD_TOOLTIP"], db.showTooltipStats and L["STATE_ON"] or L["STATE_OFF"]))
		end
	elseif cmd == "mode" then
		local order = { "avg", "weighted", "range", "crit", "dpm", "dps", "casts" }
		local nextStat = order[1]
		for i, statKey in ipairs(order) do
			if db.centerStat == statKey then
				nextStat = order[(i % #order) + 1]
				break
			end
		end
		ns.SetCenterStat(nextStat)
		print("|cff00ccff[CastMetrics]|r " .. string.format(L["CMD_CENTER_STAT"], db.centerStat))
		ns.RequestUpdate(false)
	elseif cmd == "compact" then
		db.compactNumbers = not db.compactNumbers
		print("|cff00ccff[CastMetrics]|r " .. string.format(L["CMD_COMPACT"], db.compactNumbers and L["STATE_ON"] or L["STATE_OFF"]))
		ns.RequestUpdate(false)
	elseif cmd == "debug" then
		RunDebug(arg)
	else
		PrintHelp()
	end
end

-- Coalesce / anti-rebond : évite de recalculer 50 fois par seconde si plusieurs événements tombent ensemble
local pendingFullUpdate = false
local pendingManaUpdate = false
local pendingCooldownUpdate = false
local timerScheduled = false

local function FlushUpdates()
	timerScheduled = false
	local full = pendingFullUpdate
	local manaOnly = pendingManaUpdate and not full
	local cooldownOnly = pendingCooldownUpdate and not full and not manaOnly
	pendingFullUpdate = false
	pendingManaUpdate = false
	pendingCooldownUpdate = false

	if cooldownOnly then
		if ns.UpdateAllButtonCooldowns then
			ns.UpdateAllButtonCooldowns()
		end
		return
	end

	if ns.UpdateAllButtons then
		ns.UpdateAllButtons(manaOnly)
	end
	if ns.RefreshOptionsPreview then
		ns.RefreshOptionsPreview()
	end
end

function ns.RequestUpdate(onlyMana)
	if onlyMana then
		pendingManaUpdate = true
	else
		pendingFullUpdate = true
	end

	if not timerScheduled then
		timerScheduled = true
		C_Timer.After(0.05, FlushUpdates)
	end
end

function ns.RequestCooldownUpdate()
	pendingCooldownUpdate = true

	if not timerScheduled then
		timerScheduled = true
		C_Timer.After(0.05, FlushUpdates)
	end
end

-- Table de dispatch des événements WoW (idiome Lua très courant et lisible)
local events = {}

function events.ADDON_LOADED(loadedAddon)
	if loadedAddon ~= addonName then
		return
	end

	-- Initialisation explicite recommandée sur Retail / WoW Forever
	CastMetricsDB = CastMetricsDB or {}
	if CastMetricsDB.centerStat == nil and CastMetricsDB.displayMode ~= nil then
		CastMetricsDB.centerStat = CastMetricsDB.displayMode
	end
	ApplyDefaults(CastMetricsDB, DEFAULT_DB)

	if ns.InitOptions then
		ns.InitOptions()
	end
	if ns.InitButtonOverlays then
		ns.InitButtonOverlays()
	end
end

local function RefreshPlayerCaches()
	if ns.TooltipParser and ns.TooltipParser.CacheMaxHealth then
		ns.TooltipParser.CacheMaxHealth()
	end
	if ns.TooltipParser and ns.TooltipParser.CacheWeaponDamage then
		ns.TooltipParser.CacheWeaponDamage()
	end
	if ns.ManaCalc and ns.ManaCalc.CacheMaxPowers then
		ns.ManaCalc.CacheMaxPowers()
	end
end

local specRefreshScheduled = false
local function FlushSpecRefresh()
	specRefreshScheduled = false
	RefreshPlayerCaches()
	ns.RequestUpdate(false)
end

-- Un changement de spé/talents recalcule parfois les tooltips et stats de manière asynchrone :
-- on rafraîchit tout de suite puis une seconde fois après stabilisation.
local function ScheduleSpecRefresh()
	RefreshPlayerCaches()
	ns.RequestUpdate(false)
	if not specRefreshScheduled then
		specRefreshScheduled = true
		C_Timer.After(0.6, FlushSpecRefresh)
	end
end

function events.PLAYER_ENTERING_WORLD()
	if ns.InitButtonOverlays then
		ns.InitButtonOverlays()
	end
	RefreshPlayerCaches()
	ns.RequestUpdate(false)
end

function events.ACTIONBAR_SLOT_CHANGED()
	ns.RequestUpdate(false)
end

function events.ACTIONBAR_PAGE_CHANGED()
	ns.RequestUpdate(false)
end

function events.UPDATE_BONUS_ACTIONBAR()
	ns.RequestUpdate(false)
end

function events.UPDATE_SHAPESHIFT_FORM()
	RefreshPlayerCaches()
	ns.RequestUpdate(false)
end

function events.UNIT_MAXHEALTH(unitTarget)
	if unitTarget == "player" then
		if ns.TooltipParser and ns.TooltipParser.CacheMaxHealth then
			ns.TooltipParser.CacheMaxHealth()
		end
		ns.RequestUpdate(false)
	end
end

function events.SPELL_UPDATE_COOLDOWN()
	ns.RequestCooldownUpdate()
end

function events.ACTIONBAR_UPDATE_COOLDOWN()
	ns.RequestCooldownUpdate()
end

function events.SPELL_UPDATE_CHARGES()
	ns.RequestCooldownUpdate()
end

function events.SPELLS_CHANGED()
	ScheduleSpecRefresh()
end

function events.PLAYER_SPECIALIZATION_CHANGED(unitTarget)
	if not unitTarget or unitTarget == "player" then
		ScheduleSpecRefresh()
	end
end

function events.ACTIVE_PLAYER_SPECIALIZATION_CHANGED()
	ScheduleSpecRefresh()
end

function events.PLAYER_TALENT_UPDATE()
	ScheduleSpecRefresh()
end

function events.TRAIT_CONFIG_UPDATED()
	ScheduleSpecRefresh()
end

function events.PLAYER_LEVEL_UP()
	ScheduleSpecRefresh()
end

function events.PLAYER_EQUIPMENT_CHANGED()
	RefreshPlayerCaches()
	ns.RequestUpdate(false)
end

local statTimerScheduled = false
local function FlushStatUpdate()
	statTimerScheduled = false
	RefreshPlayerCaches()
	ns.RequestUpdate(false)
end

local function ScheduleStatUpdate()
	if not statTimerScheduled then
		statTimerScheduled = true
		C_Timer.After(0.25, FlushStatUpdate)
	end
end

function events.UNIT_AURA(unitTarget)
	if unitTarget == "player" then
		ScheduleStatUpdate()
	end
end

function events.UNIT_STATS(unitTarget)
	if unitTarget == "player" then
		ScheduleStatUpdate()
	end
end

function events.UNIT_DAMAGE(unitTarget)
	if unitTarget == "player" then
		ScheduleStatUpdate()
	end
end

function events.UNIT_ATTACK_POWER(unitTarget)
	if unitTarget == "player" then
		ScheduleStatUpdate()
	end
end

function events.SPELL_POWER_CHANGED()
	ScheduleStatUpdate()
end

function events.COMBAT_RATING_UPDATE()
	ScheduleStatUpdate()
end

function events.MODIFIER_STATE_CHANGED()
	if ns.TooltipStats and ns.TooltipStats.OnModifierStateChanged then
		ns.TooltipStats.OnModifierStateChanged()
	end
end

function events.UNIT_POWER_UPDATE(unitTarget)
	if unitTarget == "player" then
		ns.RequestUpdate(true)
	end
end

function events.UNIT_MAXPOWER(unitTarget)
	if unitTarget == "player" then
		if ns.ManaCalc and ns.ManaCalc.CacheMaxPowers then
			ns.ManaCalc.CacheMaxPowers()
		end
		ns.RequestUpdate(true)
	end
end

-- Frame invisible dédiée uniquement à l'écoute des événements
local eventFrame = CreateFrame("Frame")
for eventName in pairs(events) do
	pcall(eventFrame.RegisterEvent, eventFrame, eventName)
end

eventFrame:SetScript("OnEvent", function(_, event, ...)
	local handler = events[event]
	if handler then
		handler(...)
	end
end)
