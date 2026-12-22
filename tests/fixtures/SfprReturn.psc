Scriptname SfprReturn extends Quest

; Made-up fixture for check --forms: a cast of what a wrapper returns. 0x801 is a placed reference and 0x802 a quest.
Form Function Fetch(Int aiID)
  Return Game.GetFormFromFile(aiID, "SfprFull.esm")
EndFunction
ObjectReference Function FetchRef(Int aiID)
  Return (Game.GetFormFromFile(aiID, "SfprFull.esm") as ObjectReference)
EndFunction
Form Function Stored(Int aiID)
  Form found = Game.GetFormFromFile(aiID, "SfprFull.esm")
  Return found
EndFunction
Form Function Guarded(Int aiID)
  If aiID > 0
    Return Game.GetFormFromFile(aiID, "SfprFull.esm")
  EndIf
  Return None
EndFunction
Form Function Dead(Int aiID)
  Return Game.GetFormFromFile(aiID, "SfprFull.esm")
  Return None
EndFunction
Form Function Dropped(Int aiID)
  Game.GetFormFromFile(aiID, "SfprFull.esm")
  Return None
EndFunction
Function Go()
  Quest a = Fetch(0x801) as Quest
  Quest b = Fetch(0x802) as Quest
  Quest c = (Self.Fetch(0x801) as Form) as Quest
  Quest d = (FetchRef(0x801) as Form) as Quest
  Quest e = (FetchRef(0x802) as Form) as Quest
  Quest f = Stored(0x801) as Quest
  Quest g = Guarded(0x801) as Quest
  Quest h = Dead(0x801) as Quest
  Quest i = Dropped(0x801) as Quest
  Fetch(0x801)
EndFunction
