Scriptname SfprShape extends Quest
{Made-up test script for sf-papyrus-ref check --library: what the compiler keeps. Never ships in a mod.}
CustomEvent Done
Struct Pair
  Int A
EndStruct
Int Count
Int Property Full
  Int Function Get()
    Return Count
  EndFunction
  Function Set(Int aiValue)
    Count = aiValue
  EndFunction
EndProperty
Event OnQuestInit()
EndEvent
Event Quest.OnStageSet(Quest akSender, Int aiStage, Int aiItem)
EndEvent
Event SfprShape.Done(SfprShape akSender, Var[] akArgs)
EndEvent
Function Fragment_Stage_0010_Item_00()
EndFunction
Function Spawn(Int aiCount = 1)
EndFunction
State Busy
  Function Spawn(Int aiCount = 1)
  EndFunction
EndState
