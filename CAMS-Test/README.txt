CAMS – Setup Instructions
Authors: Elizabeth Audenaert, Wesley Bixby, 
Cynthia Hanevik, Robert Hearon

Requires:
Python 3.10+



Step 1 - Download Python to environment
(Skip step if Python is already downloaded)

Python can be downloaded from the official website:

https://www.python.org/downloads/windows/

When installing, make sure to check:
“Add Python to PATH” before clicking Install Now.



Step 2  - Install required packages
In terminal / command prompt navigate into CAMS project folder,
and run requirements.txt to add external libraries

On Windows OS:
pip install -r requirements.txt

*If using an IDE open the CAMS project folder, then open terminal
within IDE and run the above command. External libraries must be
downloaded to the path in order for CAMS program to run.

**Windows Powershell navigation example: 
cd "$env:USERPROFILE\OneDrive\Desktop\CAMS"
OR
cd "$env:USERPROFILE\Downloads\CAMS" 


**Windows Command Prompt navigation example:
cd %USERPROFILE%\OneDrive\Desktop\CAMS 
OR
cd %USERPROFILE%\Downloads\CAMS
     


Step 3  - Run the program
In terminal / command prompt (or IDE terminal):

python main.py

OR from Python IDLE run module for main.py from CAMS folder

Step  4 - Default sign in:
A default admin user is coded for initial entry

username: admin
password: pswd



Optional step 4: Set CAMS application back to default

To return to clean default start program:
navigate to CAMS folder and delete these two files only: __pycache__ & cams
THEN navigate to CAMS/UI folder and delete only file: __pycache__

The default admin user login will remain in place

****************

Developed and tested with:
Visual Studio Code 1.106.3
Python 3.11.9
Windows 11 (version 25H2) 
macOS 15 (Tahoe 26.1 build) **Prototype only partially compatible** 
Pillow 12.0.0 **Pillow 12.0 may not be compatible with Python 3.9 or earlier**
Tkinter 8.6.15
CustomTkinter 5.2.2
Visual Studio Code 1.106.3