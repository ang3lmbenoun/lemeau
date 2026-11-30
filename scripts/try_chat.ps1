# Talk to your companion from PowerShell. First run creates your account; later runs sign in.
# Usage:  .\scripts\try_chat.ps1                      (novice answer)
#         .\scripts\try_chat.ps1 -Level c             (technical answer, same question)
#         .\scripts\try_chat.ps1 -Message "What is a webhook?"
param(
  [string]$Email = "meganmbenoun17@gmail.com",
  [string]$Message = "What is a trigger?",
  [ValidateSet("a","b","c")][string]$Level = "a"
)
$base = "http://localhost:8000"
$secure = Read-Host "Lemeau password (10+ characters; typed here, never in chat)" -AsSecureString
$plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
$creds = @{ email = $Email; password = $plain } | ConvertTo-Json
function Post($path, $json, $headers) {
  Invoke-RestMethod "$base$path" -Method Post -ContentType "application/json" -Body $json -Headers $headers
}
try { $r = Post "/auth/login" $creds $null }
catch {
  try { $r = Post "/auth/register" $creds $null; Write-Host "Account created." }
  catch { Write-Host "Could not sign in or register. Wrong password for this email?"; exit 1 }
}
$h = @{ Authorization = "Bearer $($r.token)" }
$companion = @{ name = "Ava"; tone = "coach"; avatar = @{ portrait = "ava_01" } } | ConvertTo-Json -Depth 5
Invoke-RestMethod "$base/companion" -Method Put -ContentType "application/json" -Body $companion -Headers $h | Out-Null
$profile = @{ preferred_name = "Angel"; scenario_answer = $Level; known_terms = @("spreadsheet") } | ConvertTo-Json
Invoke-RestMethod "$base/profile" -Method Patch -ContentType "application/json" -Body $profile -Headers $h | Out-Null
Write-Host "Asking ($Level): $Message"
$sw = [Diagnostics.Stopwatch]::StartNew()
$resp = Invoke-WebRequest "$base/chat" -Method Post -ContentType "application/json" -Headers $h -UseBasicParsing `
  -Body (@{ message = $Message } | ConvertTo-Json)
$text = ""
foreach ($block in ($resp.Content -split "`n`n")) {
  if ($block -match "event: (\w+)\s+data: (.+)") {
    $d = $Matches[2] | ConvertFrom-Json
    if ($Matches[1] -eq "token") { $text += $d.text }
    if ($Matches[1] -eq "error") { Write-Host "ERROR $($d.code): $($d.message)"; exit 1 }
  }
}
Write-Host ""; Write-Host "Ava: $text"; Write-Host ""
Write-Host ("Took {0:N1}s" -f $sw.Elapsed.TotalSeconds)
