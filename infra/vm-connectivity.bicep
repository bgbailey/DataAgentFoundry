targetScope = 'resourceGroup'

@description('Admin username for the VM')
param adminUsername string = 'azureuser'

@description('Admin password for the VM')
@secure()
param adminPassword string

@description('VM size')
param vmSize string = 'Standard_B2s'

@description('Location — must match the AI Hub region')
param location string = 'westus3'

@description('Resource ID of the AI Hub workspace')
param aiHubResourceId string

var baseName = 'dagentfndry'
var uniqueSuffix = take(uniqueString(resourceGroup().id), 6)
var vnetName = '${baseName}-vnet'
var subnetName = 'default'
var peSubnetName = 'pe-subnet'
var vmName = '${baseName}-vm'
var nicName = '${vmName}-nic'
var pipName = '${vmName}-pip'
var nsgName = '${vmName}-nsg'

// ──────────────────────────────────────────────
// Virtual Network
// ──────────────────────────────────────────────
resource vnet 'Microsoft.Network/virtualNetworks@2024-01-01' = {
  name: vnetName
  location: location
  properties: {
    addressSpace: {
      addressPrefixes: ['10.0.0.0/16']
    }
    subnets: [
      {
        name: subnetName
        properties: {
          addressPrefix: '10.0.1.0/24'
        }
      }
      {
        name: peSubnetName
        properties: {
          addressPrefix: '10.0.2.0/24'
        }
      }
    ]
  }
}

// ──────────────────────────────────────────────
// Network Security Group — allow SSH
// ──────────────────────────────────────────────
resource nsg 'Microsoft.Network/networkSecurityGroups@2024-01-01' = {
  name: nsgName
  location: location
  properties: {
    securityRules: [
      {
        name: 'AllowSSH'
        properties: {
          priority: 1000
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourcePortRange: '*'
          destinationPortRange: '22'
          sourceAddressPrefix: '*'
          destinationAddressPrefix: '*'
        }
      }
    ]
  }
}

// ──────────────────────────────────────────────
// Public IP for SSH access
// ──────────────────────────────────────────────
resource pip 'Microsoft.Network/publicIPAddresses@2024-01-01' = {
  name: pipName
  location: location
  sku: { name: 'Standard' }
  properties: {
    publicIPAllocationMethod: 'Static'
  }
}

// ──────────────────────────────────────────────
// NIC
// ──────────────────────────────────────────────
resource nic 'Microsoft.Network/networkInterfaces@2024-01-01' = {
  name: nicName
  location: location
  properties: {
    ipConfigurations: [
      {
        name: 'ipconfig1'
        properties: {
          privateIPAllocationMethod: 'Dynamic'
          subnet: {
            id: vnet.properties.subnets[0].id
          }
          publicIPAddress: {
            id: pip.id
          }
        }
      }
    ]
    networkSecurityGroup: {
      id: nsg.id
    }
  }
}

// ──────────────────────────────────────────────
// Linux VM (Ubuntu 22.04)
// ──────────────────────────────────────────────
resource vm 'Microsoft.Compute/virtualMachines@2024-07-01' = {
  name: vmName
  location: location
  properties: {
    hardwareProfile: {
      vmSize: vmSize
    }
    osProfile: {
      computerName: vmName
      adminUsername: adminUsername
      adminPassword: adminPassword
      linuxConfiguration: {
        disablePasswordAuthentication: false
      }
    }
    storageProfile: {
      imageReference: {
        publisher: 'Canonical'
        offer: '0001-com-ubuntu-server-jammy'
        sku: '22_04-lts-gen2'
        version: 'latest'
      }
      osDisk: {
        createOption: 'FromImage'
        managedDisk: {
          storageAccountType: 'Standard_LRS'
        }
      }
    }
    networkProfile: {
      networkInterfaces: [
        {
          id: nic.id
        }
      ]
    }
  }
}

// ──────────────────────────────────────────────
// Private Endpoint for AI Hub
// ──────────────────────────────────────────────
resource privateEndpoint 'Microsoft.Network/privateEndpoints@2024-01-01' = {
  name: '${baseName}-hub-pe'
  location: location
  properties: {
    subnet: {
      id: vnet.properties.subnets[1].id
    }
    privateLinkServiceConnections: [
      {
        name: '${baseName}-hub-pe-conn'
        properties: {
          privateLinkServiceId: aiHubResourceId
          groupIds: [
            'amlworkspace'
          ]
        }
      }
    ]
  }
}

// ──────────────────────────────────────────────
// Private DNS Zone for api.azureml.ms
// ──────────────────────────────────────────────
resource dnsZone 'Microsoft.Network/privateDnsZones@2020-06-01' = {
  name: 'privatelink.api.azureml.ms'
  location: 'global'
}

resource dnsZoneNotebooks 'Microsoft.Network/privateDnsZones@2020-06-01' = {
  name: 'privatelink.notebooks.azure.net'
  location: 'global'
}

// Link DNS zones to VNet
resource dnsVnetLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2020-06-01' = {
  parent: dnsZone
  name: '${vnetName}-link'
  location: 'global'
  properties: {
    virtualNetwork: {
      id: vnet.id
    }
    registrationEnabled: false
  }
}

resource dnsVnetLinkNotebooks 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2020-06-01' = {
  parent: dnsZoneNotebooks
  name: '${vnetName}-link'
  location: 'global'
  properties: {
    virtualNetwork: {
      id: vnet.id
    }
    registrationEnabled: false
  }
}

// DNS zone group to auto-register PE records
resource dnsZoneGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-01-01' = {
  parent: privateEndpoint
  name: 'default'
  properties: {
    privateDnsZoneConfigs: [
      {
        name: 'privatelink-api-azureml-ms'
        properties: {
          privateDnsZoneId: dnsZone.id
        }
      }
      {
        name: 'privatelink-notebooks-azure-net'
        properties: {
          privateDnsZoneId: dnsZoneNotebooks.id
        }
      }
    ]
  }
}

// ──────────────────────────────────────────────
// VM setup script — install Python, clone repo
// ──────────────────────────────────────────────
resource vmSetup 'Microsoft.Compute/virtualMachines/extensions@2024-07-01' = {
  parent: vm
  name: 'setup'
  location: location
  properties: {
    publisher: 'Microsoft.Azure.Extensions'
    type: 'CustomScript'
    typeHandlerVersion: '2.1'
    autoUpgradeMinorVersion: true
    settings: {
      commandToExecute: 'bash -c "apt-get update && apt-get install -y python3-pip python3-venv git && sudo -u ${adminUsername} bash -c \'cd /home/${adminUsername} && python3 -m venv .venv && . .venv/bin/activate && pip install azure-ai-agents azure-identity fastapi uvicorn python-dotenv httpx\'"'
    }
  }
}

// ──────────────────────────────────────────────
// Outputs
// ──────────────────────────────────────────────
output vmPublicIp string = pip.properties.ipAddress
output vmName string = vm.name
output sshCommand string = 'ssh ${adminUsername}@${pip.properties.ipAddress}'
output vscodeRemoteCommand string = 'code --remote ssh-remote+${adminUsername}@${pip.properties.ipAddress} /home/${adminUsername}'
