set -e
ENVF=/home/azureuser/DataAgentFoundry/.env
if [ ! -f "$ENVF" ]; then
  echo '.env not found'; exit 1
fi
sed -i 's/^AZURE_AI_PROJECT_NAME=.*/AZURE_AI_PROJECT_NAME=dagentfndry-aoai-x2yibw-project/' "$ENVF"
if grep -q '^FOUNDRY_PROJECT_ENDPOINT=' "$ENVF"; then
  sed -i 's|^FOUNDRY_PROJECT_ENDPOINT=.*|FOUNDRY_PROJECT_ENDPOINT=https://dagentfndry-aoai-x2yibw.services.ai.azure.com/api/projects/dagentfndry-aoai-x2yibw-project|' "$ENVF"
else
  printf '\nFOUNDRY_PROJECT_ENDPOINT=https://dagentfndry-aoai-x2yibw.services.ai.azure.com/api/projects/dagentfndry-aoai-x2yibw-project\n' >> "$ENVF"
fi
if grep -q '^AZURE_AI_PROJECT_ENDPOINT=' "$ENVF"; then
  sed -i 's|^AZURE_AI_PROJECT_ENDPOINT=.*|AZURE_AI_PROJECT_ENDPOINT=https://dagentfndry-aoai-x2yibw.services.ai.azure.com/api/projects/dagentfndry-aoai-x2yibw-project|' "$ENVF"
else
  printf 'AZURE_AI_PROJECT_ENDPOINT=https://dagentfndry-aoai-x2yibw.services.ai.azure.com/api/projects/dagentfndry-aoai-x2yibw-project\n' >> "$ENVF"
fi
grep -E 'AZURE_AI_PROJECT_NAME|FOUNDRY_PROJECT_ENDPOINT|AZURE_AI_PROJECT_ENDPOINT|AZURE_AI_AGENTS_ENDPOINT' "$ENVF"