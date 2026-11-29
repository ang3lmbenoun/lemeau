
## Load and run workflow #0 (PowerShell)
```
cd C:\dev\Lemeau_automation
$wf = Invoke-RestMethod -Method Post -Uri http://localhost:8000/workflows -ContentType "application/json" -InFile docs\workflows\workflow_0_gmail_to_sheet.json
$wf
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/workflows/$($wf.id)/activate"
Invoke-RestMethod http://localhost:8000/runs
```
Then email yourself with subject `Lemeau test`. A row should appear in the Tracker tab within about 2 minutes.
