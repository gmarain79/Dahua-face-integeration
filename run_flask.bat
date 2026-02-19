@echo off
echo Starting Flask App...

REM Run in background and redirect logs
start /B python app.py > flask.log 2>&1

echo Flask is now running in background.
echo Logs are being written to flask.log
