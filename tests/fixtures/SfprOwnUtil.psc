Scriptname SfprOwnUtil

Function Error(String s) Global
EndFunction

Function Notification(String s) Global
EndFunction

Function Run() Global
	Error("x")
	Notification("y")
	SfprOwnUtil.Error("z")
EndFunction
