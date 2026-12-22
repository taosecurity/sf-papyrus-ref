Scriptname SfprForms extends Quest
{Made-up test script for sf-papyrus-ref check --forms. Never ships in a mod.}
Import Game
Int Property GoodRef = 0x000801 Auto Const
Int GoneID = 0x0008FF Const
String Property Other = "SfprFull.esm" Auto Const
Int Property Changing = 0x000801 Auto
Function Go(Int aiID)
  ObjectReference a = Game.GetFormFromFile(GoodRef, "SfprFull.esm") as ObjectReference
  ObjectReference b = Game.GetFormFromFile(0x0A000802, Other) as ObjectReference
  Form c = GetFormFromFile(GoneID, Other)
  Form d = Game.GetFormFromFile(aiID, "SfprFull.esm")
  Form e = Game.GetFormFromFile(Changing, "SfprFull.esm")
  Form f = Game.GetFormFromFile(0x000801, "SfprAbsent.esm")
  Quest g = Game.GetFormFromFile(0x000802, "SfprFull.esm") as Quest
EndFunction
