param(
    [Parameter(Mandatory = $true)]
    [string]$InputFile,
    [Parameter(Mandatory = $true)]
    [string]$OutputFile
)

$ErrorActionPreference = "Stop"

$csharpCode = @'
using System;
using System.Collections.Generic;
using System.Text;
using System.Text.RegularExpressions;

public static class LexerCommentStripper
{
    private static bool IsIdentChar(char c)
    {
        return char.IsLetterOrDigit(c) || c == '_' || c == '$';
    }

    private static bool ExpectsRegexAfter(string lastToken)
    {
        if (string.IsNullOrEmpty(lastToken)) return true;
        string[] kws = { "return", "case", "throw", "in", "of", "typeof", "void", "delete", "do", "else", "new", "yield", "await" };
        foreach (string kw in kws) { if (lastToken == kw) return true; }
        char lastCh = lastToken[lastToken.Length - 1];
        if (lastCh == ')' || lastCh == ']' || lastCh == '}' || IsIdentChar(lastCh)) return false;
        return true;
    }

    public static string StripJs(string src)
    {
        var sb = new StringBuilder(src.Length);
        int n = src.Length, i = 0, braceDepth = 0;
        string lastToken = "";
        var tplDepths = new Stack<int>();

        while (i < n)
        {
            char c = src[i];
            char next = (i + 1 < n) ? src[i + 1] : '\0';

            if (c == '\'' || c == '"')
            {
                char q = c; sb.Append(c); i++;
                while (i < n)
                {
                    char ch = src[i]; sb.Append(ch); i++;
                    if (ch == '\\' && i < n) { sb.Append(src[i]); i++; }
                    else if (ch == q) break;
                }
                lastToken = "STR";
                continue;
            }

            if (c == '`')
            {
                sb.Append(c); i++;
                ReadTemplate(src, ref i, sb, tplDepths, ref braceDepth);
                lastToken = "STR";
                continue;
            }

            if (c == '}' && tplDepths.Count > 0 && tplDepths.Peek() == braceDepth)
            {
                tplDepths.Pop(); braceDepth--;
                sb.Append(c); i++;
                ReadTemplate(src, ref i, sb, tplDepths, ref braceDepth);
                lastToken = "STR";
                continue;
            }

            if (c == '/' && next == '/')
            {
                i += 2;
                while (i < n && src[i] != '\n' && src[i] != '\r') i++;
                continue;
            }

            if (c == '/' && next == '*')
            {
                i += 2;
                while (i < n)
                {
                    if (src[i] == '*' && i + 1 < n && src[i + 1] == '/') { i += 2; break; }
                    i++;
                }
                continue;
            }

            if (c == '/' && ExpectsRegexAfter(lastToken))
            {
                sb.Append(c); i++;
                bool inClass = false;
                while (i < n)
                {
                    char ch = src[i]; sb.Append(ch); i++;
                    if (ch == '\\' && i < n) { sb.Append(src[i]); i++; }
                    else if (ch == '[') inClass = true;
                    else if (ch == ']') inClass = false;
                    else if (ch == '/' && !inClass)
                    {
                        while (i < n && char.IsLetter(src[i])) { sb.Append(src[i]); i++; }
                        break;
                    }
                }
                lastToken = "REGEX";
                continue;
            }

            if (c == '{') braceDepth++;
            else if (c == '}' && braceDepth > 0) braceDepth--;

            if (IsIdentChar(c))
            {
                int start = i;
                while (i < n && IsIdentChar(src[i])) { sb.Append(src[i]); i++; }
                lastToken = src.Substring(start, i - start);
                continue;
            }

            sb.Append(c);
            if (!char.IsWhiteSpace(c)) lastToken = c.ToString();
            i++;
        }

        string cleaned = Regex.Replace(sb.ToString(), @"[ \t]+(\r?\n)", "$1");
        cleaned = Regex.Replace(cleaned, @"(\r?\n){3,}", "\n\n").TrimStart('\r', '\n');
        return cleaned.EndsWith("\n") ? cleaned : cleaned + "\n";
    }

    private static void ReadTemplate(string src, ref int i, StringBuilder sb, Stack<int> tplDepths, ref int braceDepth)
    {
        int n = src.Length;
        while (i < n)
        {
            char ch = src[i];
            if (ch == '\\' && i + 1 < n) { sb.Append(ch); sb.Append(src[i + 1]); i += 2; }
            else if (ch == '`') { sb.Append(ch); i++; return; }
            else if (ch == '$' && i + 1 < n && src[i + 1] == '{') { sb.Append("${"); i += 2; braceDepth++; tplDepths.Push(braceDepth); return; }
            else if (ch == '/' && i + 1 < n && src[i + 1] == '*')
            {
                i += 2;
                while (i < n) { if (src[i] == '*' && i + 1 < n && src[i + 1] == '/') { i += 2; break; } i++; }
            }
            else { sb.Append(ch); i++; }
        }
    }

    public static string StripXml(string src)
    {
        string cleaned = Regex.Replace(src, @"<!--[\s\S]*?-->", "");
        cleaned = Regex.Replace(cleaned, @"[ \t]+(\r?\n)", "$1");
        cleaned = Regex.Replace(cleaned, @"(\r?\n){2,}", "\n");
        return cleaned.Trim() + "\n";
    }
}
'@

if (-not ("LexerCommentStripper" -as [type])) {
    Add-Type -TypeDefinition $csharpCode -Language CSharp
}

$raw = Get-Content -Raw -Encoding UTF8 $InputFile
$ext = [System.IO.Path]::GetExtension($InputFile).ToLowerInvariant()
$result = if ($ext -in @(".svg", ".html", ".xml")) {
    [LexerCommentStripper]::StripXml($raw)
} else {
    [LexerCommentStripper]::StripJs($raw)
}

$outDir = Split-Path -Parent $OutputFile
if ($outDir -and -not (Test-Path $outDir)) { New-Item -ItemType Directory -Force -Path $outDir | Out-Null }
[System.IO.File]::WriteAllText($OutputFile, $result, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "Stripped $InputFile -> $OutputFile ($($raw.Length) -> $($result.Length) chars)"
