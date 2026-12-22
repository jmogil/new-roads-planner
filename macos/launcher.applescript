-- New Roads Planner.app: double-click it to start the planner and open it in your browser,
-- click its Dock icon to open the page again, and quit it to stop the planner.
--
-- build_app.py makes the app from this file, filling in the {{...}} values, and puts
-- planner.sh, which does the work, in the app's Resources folder.

global serverID -- process id of the server this app started; "" when there isn't one
global pageOpen -- whether the page has been opened

on run
	set serverID to ""
	set pageOpen to false
	if helper("ready " & plannerPort()) then
		-- It's already running, started in Terminal, say. Open it, and leave it to whoever started it.
		openPage()
		quit
		return
	end if
	try
		set serverID to do shell script helperCommand("start " & quoted form of plannerFolder() & " " & plannerPort() & " $PPID")
	on error message
		problem("New Roads Planner couldn't start.", message)
	end try
end run

-- Waits for the server to be ready, opens the page, then checks now and then that it's still running.
on idle
	if serverID is "" then return 5
	if not helper("running " & serverID) then
		set serverID to ""
		if pageOpen then
			problem("New Roads Planner stopped unexpectedly.", serverLog())
		else
			problem("New Roads Planner couldn't start.", serverLog())
		end if
		return 5
	end if
	if not pageOpen then
		if not helper("ready " & plannerPort()) then return 0.5
		set pageOpen to true
		openPage()
	end if
	return 5
end idle

on reopen
	if pageOpen then openPage()
end reopen

on quit
	if serverID is not "" then
		try
			do shell script helperCommand("stop " & serverID)
		end try
		set serverID to ""
	end if
	continue quit
end quit

on openPage()
	open location "http://127.0.0.1:" & plannerPort() & "/"
end openPage

on problem(heading, details)
	activate
	display alert heading message details as critical
	quit
end problem

on serverLog()
	try
		return do shell script helperCommand("log")
	on error
		return ""
	end try
end serverLog

on helper(command)
	try
		do shell script helperCommand(command)
		return true
	on error
		return false
	end try
end helper

on helperCommand(command)
	return "/bin/bash " & quoted form of (POSIX path of (path to resource "planner.sh")) & " " & command
end helperCommand

on plannerFolder()
	return "{{FOLDER}}"
end plannerFolder

on plannerPort()
	return "{{PORT}}"
end plannerPort
