param(
  [string]$StackName = "codebase-assistant-serverless",
  [string]$Region = "us-east-1",
  [Parameter(Mandatory = $true)]
  [string]$DatabaseUrl,
  [string]$OpenAiApiKey = "",
  [string]$AllowedOrigins = "http://localhost:3000",
  [string]$FrontendBucketName = "",
  [string]$LambdaSubnetIds = "",
  [string]$LambdaSecurityGroupIds = ""
)

$ErrorActionPreference = "Stop"
$templatePath = Join-Path $PSScriptRoot "..\infra\serverless\template.yaml"

sam build --template-file $templatePath
sam deploy `
  --stack-name $StackName `
  --region $Region `
  --capabilities CAPABILITY_IAM `
  --resolve-image-repos `
  --parameter-overrides `
    DatabaseUrl="$DatabaseUrl" `
    OpenAiApiKey="$OpenAiApiKey" `
    AllowedOrigins="$AllowedOrigins" `
    FrontendBucketName="$FrontendBucketName" `
    LambdaSubnetIds="$LambdaSubnetIds" `
    LambdaSecurityGroupIds="$LambdaSecurityGroupIds"
