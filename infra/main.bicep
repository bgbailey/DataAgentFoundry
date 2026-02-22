targetScope = 'resourceGroup'

@description('Base name for all resources')
param baseName string = 'dataagentfoundry'

@description('Azure region for resources')
param location string = resourceGroup().location

@description('OpenAI model deployment name')
param openAiModelName string = 'gpt-4o'

@description('OpenAI model version')
param openAiModelVersion string = '2024-11-20'

@description('OpenAI deployment SKU capacity (1K TPM units)')
param openAiCapacity int = 30

var uniqueSuffix = take(uniqueString(resourceGroup().id), 6)
var aiHubName = '${baseName}-hub-${uniqueSuffix}'
var aiProjectName = '${baseName}-proj'
var openAiName = '${baseName}-aoai-${uniqueSuffix}'
var storageName = take('${replace(baseName, '-', '')}st${uniqueSuffix}', 24)
var keyVaultName = take('${baseName}-kv-${uniqueSuffix}', 24)

// ──────────────────────────────────────────────
// Storage Account (required by AI Hub)
// ──────────────────────────────────────────────
resource storageAccount 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: storageName
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    accessTier: 'Hot'
    supportsHttpsTrafficOnly: true
    minimumTlsVersion: 'TLS1_2'
  }
}

// ──────────────────────────────────────────────
// Key Vault (required by AI Hub)
// ──────────────────────────────────────────────
resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: keyVaultName
  location: location
  properties: {
    sku: { family: 'A', name: 'standard' }
    tenantId: subscription().tenantId
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    enableRbacAuthorization: true
    accessPolicies: []
  }
}

// ──────────────────────────────────────────────
// Azure OpenAI
// ──────────────────────────────────────────────
resource openAi 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: openAiName
  location: location
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: openAiName
    publicNetworkAccess: 'Enabled'
  }
}

resource openAiDeployment 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: openAi
  name: openAiModelName
  sku: {
    name: 'GlobalStandard'
    capacity: openAiCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: openAiModelName
      version: openAiModelVersion
    }
  }
}

// ──────────────────────────────────────────────
// AI Foundry Hub
// ──────────────────────────────────────────────
resource aiHub 'Microsoft.MachineLearningServices/workspaces@2024-10-01' = {
  name: aiHubName
  location: location
  kind: 'Hub'
  sku: { name: 'Basic', tier: 'Basic' }
  identity: { type: 'SystemAssigned' }
  properties: {
    friendlyName: 'DataAgentFoundry Hub'
    description: 'AI Foundry hub for the NetBridge Analytics orchestrator demo'
    storageAccount: storageAccount.id
    keyVault: keyVault.id
    publicNetworkAccess: 'Enabled'
  }
}

// ──────────────────────────────────────────────
// AI Hub ↔ OpenAI Connection
// ──────────────────────────────────────────────
resource openAiConnection 'Microsoft.MachineLearningServices/workspaces/connections@2024-10-01' = {
  parent: aiHub
  name: 'aoai-connection'
  properties: {
    category: 'AzureOpenAI'
    authType: 'AAD'
    target: openAi.properties.endpoint
    metadata: {
      ApiType: 'Azure'
      ResourceId: openAi.id
    }
  }
}

// ──────────────────────────────────────────────
// AI Foundry Project
// ──────────────────────────────────────────────
resource aiProject 'Microsoft.MachineLearningServices/workspaces@2024-10-01' = {
  name: aiProjectName
  location: location
  kind: 'Project'
  sku: { name: 'Basic', tier: 'Basic' }
  identity: { type: 'SystemAssigned' }
  properties: {
    friendlyName: 'NetBridge Orchestrator'
    description: 'AI Foundry project for the NetBridge Analytics orchestrator agent'
    hubResourceId: aiHub.id
    publicNetworkAccess: 'Enabled'
  }
  dependsOn: [openAiConnection]
}

// ──────────────────────────────────────────────
// Outputs
// ──────────────────────────────────────────────
output resourceGroupName string = resourceGroup().name
output aiHubName string = aiHub.name
output aiProjectName string = aiProject.name
output aiProjectId string = aiProject.id
output openAiEndpoint string = openAi.properties.endpoint
output openAiName string = openAi.name
output openAiDeploymentName string = openAiDeployment.name
output storageAccountName string = storageAccount.name
output keyVaultName string = keyVault.name
