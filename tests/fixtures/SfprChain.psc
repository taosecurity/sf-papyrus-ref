Scriptname SfprChain extends Quest

; Made-up fixture for check --forms: casts in a row. 0x801 is a placed reference and 0x802 a quest in SfprFull.esm.
Function Go()
  Quest a = (Game.GetFormFromFile(0x801, "SfprFull.esm") as Form) as Quest
  Quest b = (Game.GetFormFromFile(0x802, "SfprFull.esm") as Form) as Quest
  Quest c = ((Game.GetFormFromFile(0x802, "SfprFull.esm") as ScriptObject) as Form) as Quest
  Quest d = ((Game.GetFormFromFile(0x802, "SfprFull.esm") as ObjectReference) as Var) as Quest
  Quest e = ((Game.GetFormFromFile(0x801, "SfprFull.esm") as ObjectReference) as Var) as Quest
  Int f = (Game.GetFormFromFile(0x801, "SfprFull.esm") as Bool) as Int
  Quest g = (Game.GetFormFromFile(0x801, "SfprFull.esm") as Var) as Quest
  Quest h = ((Game.GetFormFromFile(0x801, "SfprFull.esm") as Form) as ScriptObject) as Quest
EndFunction
