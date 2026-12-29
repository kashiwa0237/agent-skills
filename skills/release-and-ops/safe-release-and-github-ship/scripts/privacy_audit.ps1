param(
    [Parameter(Mandatory = $true)]
    [string]$TargetDir
)

$ErrorActionPreference = "Stop"

$selfPath = [System.IO.Path]::GetFullPath($MyInvocation.MyCommand.Path)
$userName = [Regex]::Escape($env:USERNAME)
$pattern = "($userName|C:\\Users\\[A-Za-z0-9_-]+|/Users/[A-Za-z0-9_-]+|/home/[A-Za-z0-9_-]+|[A-Za-z]:\\Downloads\\|password\s*[:=]|api[_-]?key\s*[:=]|secret[_-]?key\s*[:=]|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,})"

$files = Get-ChildItem -Path $TargetDir -Recurse -File | Where-Object {
    $_.FullName -ne $selfPath -and
    $_.Extension -in @(".js", ".ts", ".jsx", ".tsx", ".json", ".md", ".html", ".css", ".svg", ".ps1", ".py", ".sh", ".yml", ".yaml") -and
    $_.FullName -notmatch "\\(\.git|node_modules|vendor)\\"
}

$hits = @()
foreach ($f in $files) {
    $matched = Select-String -Path $f.FullName -Pattern $pattern -CaseSensitive:$false
    if ($matched) { $hits += $matched }
}

Write-Host "Scanned $($files.Count) text files in $TargetDir"
if ($hits.Count -eq 0) {
    Write-Host "PASS: 0 potential privacy/path/secret leaks detected."
    exit 0
} else {
    Write-Host "ALERT: Found $($hits.Count) potential leak(s):"
    foreach ($h in $hits) {
        Write-Host "  $($h.Path):$($h.LineNumber) -> $($h.Line.Trim())"
    }
    exit 1
}
