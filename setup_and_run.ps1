$ErrorActionPreference = "Stop"

# Find the rag_app folder.
$ProjectPath = Join-Path $PSScriptRoot "rag_app"

# Move into rag_app.
Set-Location $ProjectPath

Write-Host "===================================="
Write-Host " Dynamic RAG Project Setup"
Write-Host "===================================="

# Check Python.
Write-Host "Checking Python..."

python --version

# Create virtual environment.
if (-not (Test-Path ".\venv")) {

    Write-Host "Creating virtual environment..."

    python -m venv venv
}

# Activate virtual environment.
Write-Host "Activating virtual environment..."

Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force

.\venv\Scripts\Activate.ps1

# Upgrade pip.
Write-Host "Upgrading pip..."

python -m pip install --upgrade pip

# Install requirements.
Write-Host "Installing Python packages..."

pip install -r requirements.txt

# Create .env if it does not exist.
if (-not (Test-Path ".env")) {

    Write-Host "Creating .env file..."

    Copy-Item ".env.example" ".env"
}

# Check Ollama.
Write-Host "Checking Ollama..."

ollama --version

# Download chat model.
Write-Host "Downloading llama3.2..."

ollama pull llama3.2

# Download embedding model.
Write-Host "Downloading nomic-embed-text..."

ollama pull nomic-embed-text

# Display installed models.
Write-Host "Installed Ollama models:"

ollama list

# Start Streamlit.
Write-Host "Starting Streamlit application..."

streamlit run app.py