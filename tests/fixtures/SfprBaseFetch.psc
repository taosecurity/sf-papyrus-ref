Scriptname SfprBaseFetch extends Quest
{Made-up test script for sf-papyrus-ref check --forms: a wrapper that other scripts inherit. Never ships in a mod.}
Form Function Fetch(Int aiID = 0x0008FD)
  Return Game.GetFormFromFile(aiID, "SfprFull.esm")
EndFunction
Form Function Shadowed(Int aiID)
  Return Game.GetFormFromFile(aiID, "SfprFull.esm")
EndFunction
