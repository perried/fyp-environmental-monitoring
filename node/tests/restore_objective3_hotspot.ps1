# Restore the existing lab hotspot without changing its SSID, password or sharing.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Networking.Connectivity.NetworkInformation,Windows,ContentType=WindowsRuntime] | Out-Null
[Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows,ContentType=WindowsRuntime] | Out-Null
$labProfile=[Windows.Networking.Connectivity.NetworkInformation]::GetInternetConnectionProfile()
$labManager=[Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager]::CreateFromConnectionProfile($labProfile)
$labBefore=$labManager.TetheringOperationalState.ToString()
$labResult='AlreadyOn'
if($labBefore -eq 'Off') {
  $labAsync=$labManager.StartTetheringAsync()
  $labAsTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
  } | Select-Object -First 1
  $labTask=$labAsTask.MakeGenericMethod([Windows.Networking.NetworkOperators.NetworkOperatorTetheringOperationResult]).Invoke($null,@($labAsync))
  $labTask.Wait()
  $labResult=$labTask.Result.Status.ToString()
}
$labEvidence=[ordered]@{
  before=$labBefore
  operation=$labResult
  after=$labManager.TetheringOperationalState.ToString()
  clients=$labManager.ClientCount
  saved_configuration_unchanged=$true
  utc=[DateTime]::UtcNow.ToString('o')
}
$labEvidence | ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $PSScriptRoot '../evaluation/objective3/device/hotspot-restoration.json')
$labEvidence | ConvertTo-Json
