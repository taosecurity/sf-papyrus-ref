Scriptname SfprBranch extends Quest
{Made-up test script for sf-papyrus-ref check --forms: functions that may not look their ID up. Never ships in a mod.}
String Property Full = "SfprFull.esm" Auto Const
Form Function Zero(Int aiID)
  If aiID == 0
    Return None
  EndIf
  Return Game.GetFormFromFile(aiID, "SfprFull.esm")
EndFunction
Form Function Which(Int aiID, Bool abBase)
  If abBase
    Return Game.GetFormFromFile(aiID, "SfprBase.esm")
  EndIf
  Return Game.GetFormFromFile(aiID, "SfprFull.esm")
EndFunction
Form Function Either(Int aiID)
  Form found = Game.GetFormFromFile(aiID, "SfprBase.esm")
  If found == None
    found = Game.GetFormFromFile(aiID, "SfprFull.esm")
  EndIf
  Return found
EndFunction
Form Function Flagged(Int aiID)
  Bool skip = aiID == 0
  If !skip
    Return Game.GetFormFromFile(aiID, "SfprFull.esm")
  EndIf
  Return None
EndFunction
Form Function Guarded(Int aiID)
  If !Game.IsPluginInstalled(Full)
    Debug.Trace("no plugin for " + aiID)
    Return None
  EndIf
  Return Game.GetFormFromFile(aiID, "SfprFull.esm")
EndFunction
Function Go()
  Zero(0)
  Zero(0x000801)
  Which(0x000803, False)
  Either(0x000803)
  Flagged(0)
  Guarded(0x000803)
  Guarded(0x0008FD)
  Inline(0)
  After(0x0008FC)
EndFunction
Form Function Inline(Int aiID)
  If aiID != 0 && Game.GetFormFromFile(aiID, "SfprFull.esm")
    Return Self
  EndIf
  Return None
EndFunction
Form Function After(Int aiID)
  If Game.GetFormFromFile(aiID, "SfprFull.esm") == None && aiID != 0
    Return Self
  EndIf
  Return None
EndFunction
