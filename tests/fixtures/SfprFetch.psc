Scriptname SfprFetch extends Quest
{Made-up test script for sf-papyrus-ref check --forms: IDs passed through a function. Never ships in a mod.}
Int Property GoodRef = 0x000801 Auto Const
Int Property GoneID = 0x0008FF Auto Const
String Property Other = "SfprBase.esm" Auto Const
Int Property Changing = 0x000801 Auto
ObjectReference Function Fetch(Int aiID)
  ; One lookup at every call, so a wrong ID is an error.
  ; SfprBranch.psc has the functions
  ; that test a parameter first.
  Return Game.GetFormFromFile(aiID, "SfprFull.esm") as ObjectReference
EndFunction
Form Function FetchIn(String asFile, Int aiID)
  Return Game.GetFormFromFile(aiID, asFile)
EndFunction
Form Function FetchNext(Int aiID)
  aiID = aiID + 1
  Return Game.GetFormFromFile(aiID, "SfprFull.esm")
EndFunction
Form Function FetchTwice(Int aiID)
  Return FetchIn(Other, aiID)
EndFunction
Form Function Pick(Int aiID) global
  Return Game.GetFormFromFile(aiID, "SfprFull.esm")
EndFunction
Function Go()
  Fetch(GoodRef)
  Self.Fetch(GoneID)
  Fetch(0x000802)
  Fetch(Changing)
  FetchIn(Other, 0x000802)
  FetchIn("SfprBase.esm", 0x000803)
  FetchNext(0x0008FF)
  FetchTwice(0x0008FF)
  SfprFetch.Pick(0x0008FE)
EndFunction
