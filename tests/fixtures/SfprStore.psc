Scriptname SfprStore extends Quest

; Made-up fixture for check --forms, compiled with -optimize: a lookup kept in a variable, whose type a later statement
; tests. 0x801 is a placed object reference.
ObjectReference Function FetchRef(Int aiID)
  ObjectReference found = Game.GetFormFromFile(aiID, "SfprFull.esm") as ObjectReference
  Actor person = found as Actor
  If person
    Return None
  EndIf
  Return found
EndFunction
Form Function Stored(Int aiID)
  Form kept = Game.GetFormFromFile(aiID, "SfprFull.esm")
  Return kept
EndFunction
Function Go()
  ObjectReference placed = Game.GetFormFromFile(0x801, "SfprFull.esm") as ObjectReference
  Actor person = placed as Actor
  Form any = Game.GetFormFromFile(0x801, "SfprFull.esm")
  Quest work = any as Quest
  ObjectReference fetched = FetchRef(0x801)
  Actor other = fetched as Actor
  Quest later = Stored(0x801) as Quest
  Quest both = (Game.GetFormFromFile(0x801, "SfprFull.esm") as Form) as Quest
EndFunction
