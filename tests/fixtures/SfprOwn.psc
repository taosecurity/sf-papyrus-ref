Scriptname SfprOwn extends SfprOptions

; Made-up fixture for check: a call on another object of the script's own type.
Function Go(SfprOwn akOther)
  akOther.Tell()
EndFunction
Function Tell()
EndFunction
