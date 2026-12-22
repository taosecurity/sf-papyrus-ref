Scriptname SfprChildFetch extends SfprMidFetch
{Made-up test script: the calls of the wrappers. Never ships in a mod.}
Int Property Gone = 0x000999 Auto Const
Function Go()
  ; Shadowed is replaced in between, and Parent. calls are not followed.
  Shadowed(0x000999)
  Parent.Fetch(0x000999)
  Fetch(Gone)
  Self.Fetch(0x0008FF)
  Fetch()
EndFunction
