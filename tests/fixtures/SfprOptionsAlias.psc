Scriptname SfprOptionsAlias extends ReferenceAlias
{A test fixture for sf-papyrus-ref's repeat-registration rule. Made up for the tests; it does nothing useful.}

Event OnPlayerLoadGame()
  GetOwningQuest().Start()
EndEvent

Event OnLocationChange(Location akOldLoc, Location akNewLoc)
  Tell()
EndEvent

Function Tell()
  (GetOwningQuest() as SfprOptions).Refresh()
EndFunction

Function Start()
  RegisterForGameplayOptionChangedEvent()
EndFunction
