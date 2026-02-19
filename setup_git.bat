@echo off
echo Initializing Git Repository...
git init
git add .
git commit -m "Initial Load of Dahua Sync System"
git branch -M main
git remote add origin https://github.com/adilziaqureshi/dahua_integration.git
echo.
echo Pushing to GitHub...
git push -u origin main
echo.
echo Done.
pause
