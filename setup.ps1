# Creates .env with random passwords. Run once, from this folder:
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

if (Test-Path -LiteralPath ".env") {
    Write-Host ".env already exists, so nothing was changed."
} else {
    $letters = "abcdefghjkmnpqrstuvwxyz23456789".ToCharArray()
    $random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    function New-Password([int]$length) {
        $bytes = New-Object byte[] $length
        $random.GetBytes($bytes)
        -join ($bytes | ForEach-Object { $letters[$_ % $letters.Length] })
    }
    $lines = Get-Content -LiteralPath ".env.example" | ForEach-Object {
        if ($_ -match "^POSTGRES_PASSWORD=change-me") { "POSTGRES_PASSWORD=" + (New-Password 28) }
        elseif ($_ -match "^(DEMO_\w+_PASSWORD)=change-me") { $Matches[1] + "=" + (New-Password 12) }
        else { $_ }
    }
    # UTF-8 without a byte-order mark: Docker Compose cannot read one.
    [System.IO.File]::WriteAllLines((Join-Path $PSScriptRoot ".env"), [string[]]$lines)
    Write-Host "Created .env with random passwords."
}

Write-Host ""
Write-Host "Demo accounts:"
$names = @{ SUPER_ADMIN = "superadmin"; ORG_ADMIN = "orgadmin"; DEPT_STAFF = "deptstaff"; VIEWER = "viewer" }
Get-Content -LiteralPath ".env" | ForEach-Object {
    if ($_ -match "^DEMO_(\w+)_PASSWORD=(.+)$") { "  {0,-26} {1}" -f ($names[$Matches[1]] + "@example.com"), $Matches[2] }
}
Write-Host ""
Write-Host "Next: docker compose up --build -d     then open http://localhost:8080"
