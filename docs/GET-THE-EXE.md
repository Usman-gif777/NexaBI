# Getting NexaBI-Setup.exe (for you, once)

Customers only ever receive **NexaBI-Setup.exe**: double-click, Next, done. It contains the app, its own Python
runtime and the web interface. Nothing else is installed by the customer, and no admin rights are needed
(per-user install). On first launch Windows may download Microsoft's WebView2 component if the PC lacks it
(already present on Windows 11 and updated Windows 10).

A Windows .exe can only be built by Windows. You do not need a Windows build PC: GitHub does it for free.

1. Create a GitHub repository and upload this project (the complete-project zip, unzipped).
2. Open the repository -> **Actions** -> **Build Windows installer** -> **Run workflow**.
3. After about 15-25 minutes download **NexaBI-Setup** from the run's *Artifacts* (a zip containing NexaBI-Setup.exe).
4. Give NexaBI-Setup.exe to customers (e-mail, website, USB).

Status: the workflow has NOT been run yet. The first run may fail on a small detail; send the red step's log and it
gets fixed. Until you sign the file with a code-signing certificate, Windows SmartScreen shows "unknown publisher";
customers click **More info -> Run anyway**.
