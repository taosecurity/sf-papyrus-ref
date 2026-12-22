Scriptname SfprReturnChild extends SfprReturn

; Made-up fixture for check --forms: the cast is in a script that extends the wrapper's script.
Function Run()
  Quest a = Fetch(0x801) as Quest
EndFunction
