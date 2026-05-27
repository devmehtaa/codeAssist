param(
  [Parameter(Mandatory = $true)]
  [string]$BucketName,
  [Parameter(Mandatory = $true)]
  [string]$DistributionId,
  [Parameter(Mandatory = $true)]
  [string]$ApiBaseUrl
)

$ErrorActionPreference = "Stop"
$frontendDir = Join-Path $PSScriptRoot "..\frontend"

Push-Location $frontendDir
try {
  $env:NEXT_PUBLIC_API_BASE_URL = $ApiBaseUrl
  npm ci
  npm run build
  aws s3 sync out "s3://$BucketName" --delete
  aws cloudfront create-invalidation --distribution-id $DistributionId --paths "/*"
}
finally {
  Pop-Location
}
