"""Shared IDs and constants for Lucas Awakening, Rebalance and Hero's Mark (#13)."""

from __future__ import annotations

# Creature rows (fixing the stock ID family is intentional and stored in the dump).
LUCAS_ONE = 0x130711
LUCAS_TWO = 0x130712
LUCAS_THREE = 0x130713
LUCAS_FOUR = 0x130714
LUCAS_FIVE = 0x130715
LUCAS_SIX = 0x130716

# Stock skill rows.
LUCAS_SKILL_PASSIVE = 1050385  # 0x100711

# Stock Lucas infection marker (36769794 / 0x2311002). Precondition 150 compares
# this exact effect id, so all ally-infection paths reuse it instead of cloning a
# second marker id.
INFECTION_MARK_EFF = 36769794
LUCAS_S2_BUFF_EFF = 37163009
LUCAS_S2_BUFF_CLONE_EFF = 37163013  # hp_percent_caps clone of the S2 buff
LUCAS_SKILL1 = 1050386         # 0x100712
LUCAS_SKILL2 = 1050387         # 0x100713
LUCAS_SKILL3 = 1050388         # 0x100714
LUCAS_SKILL_HELPER = 1050389    # 0x100715

# New Awakening skill (next free hero-skill slot after the passive helper).
LUCAS_AWAKE_SKILL_ID = 0x100716
LUCAS_AWAKE_NAME = "Waaagaaarrrrr"
LUCAS_AWAKE_ICON = "SkillIcon_Woryeong_00"
LUCAS_AWAKE_HPF = 347
LUCAS_AWAKE_APF = 78.4

# New StartTurn helpers carrying the gated Defense aura (1-tile Square_Self)
# and, for the Soul Gear wing Lv10 link, the 5-Infected zombie effect. Both
# helpers use a one-turn status duration so the aura/zombie stop with the gate.
LUCAS_SKILL_AURA_HELPER = 0x100717       # 1050391
LUCAS_SKILL_AURA_WING_HELPER = 0x100718  # 1050392

# New Awakening effects.
LUCAS_AWAKE_DMG_EFF = 0x10071101
LUCAS_AWAKE_FSP_EFF = 0x10071103
LUCAS_AWAKE_TAKEN_EFF = 0x10071104

# Rebalance-created effects.
LUCAS_S1_IGNORE_DEF_EFF = 0x10071105
LUCAS_S3_IGNORE_DEF_EFF = 0x10071107
LUCAS_PASSIVE_ATK_RATE_EFF = 0x10071109
LUCAS_PASSIVE_DEF_DOWN_EFF = 0x1007110A
LUCAS_PASSIVE_INFECTION_LINK_EFF = 0x1007110B
LUCAS_PASSIVE_AURA_LINK_EFF = 0x1007110C
LUCAS_PASSIVE_AURA_WING_LINK_EFF = 0x1007110D
LUCAS_PASSIVE_ZOMBIE_EFF = 0x1007110E

# Hero's Mark. Reuses Jenny Cowgirl's stock "Wild West Girl" mark icon
# (sheriff hat with a star badge); no custom icon bundle is added.
LUCAS_MARK_SOULGEAR_ID = 0x13071110
LUCAS_MARK_NAME = "Kraaagrr?"
LUCAS_MARK_ICON = "UI_Icon_Markofhero_WesternGirl_01"
LUCAS_MARK_ICON_FOLDER = "Soulgear_Theme_100"
LUCAS_MARK_SKILL_GROUP_ID = 20566
LUCAS_MARK_SET_GROUP_ID = 30066
LUCAS_SET_SKILL_ID = 11557013
LUCAS_SET_EFFECT_FSP_ID = 0x10071120
LUCAS_SET_EFFECT_DEF_DOWN_ID = 0x10071121

# Stock effect donors referenced by the three feature modules.
PASSIVE_HP_RATE_EFF = 25694248
PASSIVE_DEF_RATE_EFF = 19140723
LUCAS_PASSIVE_HP_RATE_EFF = PASSIVE_HP_RATE_EFF
LUCAS_PASSIVE_DEF_RATE_EFF = PASSIVE_DEF_RATE_EFF
SOULGEAR_ZOMBIE_EFF = 38211586
DONOR_AP_UP_RATE_EFF = 22614168
DONOR_DR_DOWN_CONST_EFF = 20189256
DONOR_FSP_UTILITY_EFF = 23531795
DONOR_DAMAGE_TAKEN_EFF = 154144903
DONOR_IGNORE_DEF_EFF = 22351875
DONOR_FSP_BUFF_EFF = 23662608  # 2+ Balance party: +10% Final Skill Power (precondition 125)
DONOR_SET_IGNORE_DEF_EFF = 156242072  # Noble Kin 2pc: IgnoreDefenceRateBuff 3,000
DONOR_MARK_SOULGEAR_ID = 302465296

# Rebirth donor (Paper-type, Blue Awakening Stone 2228277, 160 stones).
REBIRTH_DONOR_CREATURE = 1249317
REBIRTH_STONE_ID = 2228277
