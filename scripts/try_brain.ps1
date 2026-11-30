# Ask Lemeau to build a workflow from one sentence. It only proposes; nothing is saved.
# Usage:  .\scripts\try_brain.ps1
#         .\scripts\try_brain.ps1 -Message "Every time a customer emails about an invoice, post it in Slack"
param(
  [string]$Email = "meganmbenoun17@gmail.com",
  [string]$Message = "When a job email arrives, add it to my Job Tracker sheet and tell me in Slack."
)
$base = "http://localhost:8000"
$secure = Read-Host "Lemeau password (typed here, never in chat)" -AsSecureString
$plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
$creds = @{ email = $Email; password = $plain } | ConvertTo-Json
try { $r = Invoke-RestMethod "$base/auth/login" -Method Post -ContentType "application/json" -Body $creds }
catch { Write-Host "Could not sign in."; exit 1 }
$h = @{ Authorization = "Bearer $($r.token)" }
Write-Host "Asking: $Message"
$sw = [Diagnostics.Stopwatch]::StartNew()
try {
  $p = Invoke-RestMethod "$base/brain/propose" -Method Post -ContentType "application/json" -Headers $h `
    -Body (@{ message = $Message } | ConvertTo-Json) -TimeoutSec 300
} catch {
  Write-Host "ERROR: $($_.ErrorDetails.Message)"; exit 1
}
Write-Host ""
Write-Host ("Worked: {0}   Tries: {1}   Took {2:N1}s" -f $p.ok, $p.tries, $sw.Elapsed.TotalSeconds)
Write-Host "Summary: $($p.plain_summary)"
foreach ($n in $p.needs) { Write-Host "  Needs from you: $($n.question)   [$($n.path)]" }
foreach ($pr in $p.problems) { Write-Host "  Still wrong: $pr" }
Write-Host ""
Write-Host "Steps:"
Write-Host "  trigger: $($p.spec.trigger.type)"
foreach ($s in $p.spec.steps) { Write-Host "  - $($s.id): $($s.type)" }
$p | ConvertTo-Json -Depth 20 | Out-File "$PSScriptRoot\last_proposal.json" -Encoding utf8
Write-Host ""; Write-Host "Full proposal saved to scripts\last_proposal.json"
