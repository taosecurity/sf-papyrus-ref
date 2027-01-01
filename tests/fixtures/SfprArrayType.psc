Scriptname SfprArrayType extends Quest
{Made-up test script for sf-papyrus-ref: tests of an array's type, which a .pex stores in a way of their own. Never ships in a mod.}
Struct Pair
  Int A
EndStruct

Function Show(Var[] akThings)
  If akThings is Form[]
    Debug.Trace("forms")
  ElseIf akThings is Pair[]
    Debug.Trace("pairs")
  ElseIf akThings[0] is Form
    Debug.Trace("one form")
  EndIf
EndFunction

Event OnQuestInit()
  Debug.Trace("after")
EndEvent
