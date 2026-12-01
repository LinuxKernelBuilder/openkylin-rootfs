$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$stem = 'openkylin-rootfs-amd64-minimal'
$tag = $env:GITHUB_SHA
if ($env:CANDIDATE -ne 'true') {
    $tag = gh release view --json tagName --jq .tagName
    if ($LASTEXITCODE) { throw 'Cannot identify stable release' }
    gh release download $tag --pattern "$stem.*" --dir inputs
    if ($LASTEXITCODE) { throw 'Release download failed' }
}
$archive = (Resolve-Path "inputs/$stem.tar.gz").Path
$expected = (Get-Content "inputs/$stem.sha256" | Where-Object { $_.EndsWith("  $stem.tar.gz") }).Split(' ')[0]
if ((Get-FileHash -Algorithm SHA256 $archive).Hash -ne $expected) { throw 'Archive hash mismatch' }
if (!(Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    if ($env:CANDIDATE -eq 'true') { throw 'Required WSL2 runtime unavailable' }
    Add-Content $env:GITHUB_STEP_SUMMARY "WSL unavailable on this runner; guest not tested."
    return
}
$vm = Get-WindowsOptionalFeature -Online -FeatureName VirtualMachinePlatform
if ($vm.State -ne 'Enabled') {
    if ($env:CANDIDATE -eq 'true') { throw "Required VirtualMachinePlatform: $($vm.State)" }
    Add-Content $env:GITHUB_STEP_SUMMARY "WSL2 unavailable: VirtualMachinePlatform state is $($vm.State); guest not tested."
    return
}
$name = "openkylin-lab-$env:GITHUB_RUN_ID"
$target = Join-Path $env:RUNNER_TEMP $name
$output = wsl.exe --import $name $target $archive --version 2 2>&1 | Out-String
$status = $LASTEXITCODE
if ($status) {
    $message = $output.Replace([string][char]0, '')
    if ($message -match '0x80370102|HCS_E_HYPERV_NOT_INSTALLED|WSL_E_WSL_OPTIONAL_COMPONENT_REQUIRED|0x8007019e') {
        if ($env:CANDIDATE -eq 'true') { throw "Required WSL2 unavailable: $message" }
        Add-Content $env:GITHUB_STEP_SUMMARY "WSL2 virtualization unavailable; guest not tested."
        return
    }
    throw "WSL import failed ($status) $message"
}
try {
    $result = wsl.exe -d $name --exec /bin/sh -ec '. /etc/os-release; test "$ID" = openkylin && test "$(dpkg --print-architecture)" = amd64 && echo OPENKYLIN_WSL_OK'
    if ($LASTEXITCODE -or $result -notcontains 'OPENKYLIN_WSL_OK') { throw 'WSL guest test failed' }
    Add-Content $env:GITHUB_STEP_SUMMARY "WSL2 imported and started $tag ($stem)."
} finally {
    wsl.exe --unregister $name
}
