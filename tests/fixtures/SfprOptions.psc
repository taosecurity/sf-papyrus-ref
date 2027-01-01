Scriptname SfprOptions extends Quest
{A test fixture for sf-papyrus-ref's repeat-registration rule. Made up for the tests; it does nothing useful.}

Event OnQuestInit()
  RegisterForGameplayOptionChangedEvent()
  RegisterForRemoteEvent(Game.GetPlayer(), "OnPlayerLoadGame")
EndEvent

Event Actor.OnPlayerLoadGame(Actor akSender)
  Refresh()
EndEvent

Function Refresh()
  RegisterForGameplayOptionChangedEvent()
EndFunction
