
@echo off

cd /d C:\software

call virtualenv\Scripts\activate.bat

cd /d C:\software\tripathi

echo ==========================
echo Pulling latest changes
echo ==========================
git pull

echo ==========================
echo Backing up database
echo ==========================
copy /Y /B db.sqlite3 backup.sqlite3

echo ==========================
echo Adding changes
echo ==========================
git add -A

echo ==========================
echo Committing changes
echo ==========================
git commit -m "db file"

echo ==========================
echo Pushing changes
echo ==========================
git push

echo ==========================
echo Starting Django server
echo ==========================
python manage.py migrate
python manage.py runserver

pause
