Scriptname SfprCast extends Quest
{Made-up test script for sf-papyrus-ref check --forms: script names given to CastAs. Never ships in a mod.}
String OwnName = "SfprCast" Const
String Property Typo = "SfprSpace:Tipo" Auto Const
String Property Changing = "SfprCast" Auto
ScriptObject Function Fetch(Quest akQuest, String asName)
  Return akQuest.CastAs(asName)
EndFunction
Function Go(Quest akQuest)
  akQuest.CastAs(OwnName)
  akQuest.CastAs("ObjectReference")
  akQuest.CastAs(Typo)
  akQuest.CastAs("SfprOther")
  akQuest.CastAs(Changing)
  CastAs("SfprOther")
EndFunction
