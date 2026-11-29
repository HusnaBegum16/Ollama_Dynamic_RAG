# Dynamic RAG using Ollama and AWS Textract

This project implements a Retrieval-Augmented Generation (RAG)
application using:

- Ollama for local LLM inference
- Ollama embeddings
- AWS Textract for OCR
- LangChain for document processing and splitting
- FAISS for vector storage and similarity search
- Streamlit for the user interface

## Features

1. Upload PDF and DOCX files.
2. Extract selectable PDF text using pypdf.
3. Extract DOCX paragraphs and tables using python-docx.
4. Use AWS Textract to OCR scanned PDF pages.
5. Use AWS Textract to OCR embedded DOCX images.
6. Optionally extract tables from PDF pages using Textract.
7. Adjust chunk size dynamically.
8. Adjust chunk overlap dynamically.
9. Select Recursive or Structure-aware chunking.
10. Create embeddings using Ollama.
11. Store embeddings in FAISS.
12. Retrieve relevant chunks and generate answers using Ollama.

## Requirements

- Python 3.10 or newer
- Ollama installed and running
- AWS account if Textract OCR is required
- Poppler installed if PDF OCR is required

## Install Ollama models

Run these commands in PowerShell:

    ollama pull llama3.2
    ollama pull nomic-embed-text

Check installed models:

    ollama list

## Install Python dependencies

Open PowerShell inside the rag_app folder.

Create a virtual environment:

    python -m venv venv

Activate it:

    .\venv\Scripts\Activate.ps1

Install packages:

    python -m pip install --upgrade pip
    pip install -r requirements.txt

Create your environment file:

    Copy-Item .env.example .env

## AWS Textract configuration

Install AWS CLI and configure credentials:

    aws configure

Enter your AWS Access Key ID, Secret Access Key,
default region and output format when prompted.

Use a region where AWS Textract is available.

Check your AWS identity:

    aws sts get-caller-identity

The IAM identity needs permission to call the Textract operations
used by this application:

- textract:DetectDocumentText
- textract:AnalyzeDocument

Do not share your AWS credentials.

## Poppler for PDF OCR

The application uses pdf2image to render PDF pages before sending
them to Textract.

Install Poppler for Windows and add its bin directory to PATH.

Open a new PowerShell window after changing PATH.

If Poppler is not installed, normal selectable PDF text extraction
can still work, but PDF OCR rendering will fail.

## Run the application

Make sure Ollama is running.

From the rag_app folder, run:

    streamlit run app.py

Streamlit will show a local URL in the terminal.
Open that URL in your browser.

## How to use

1. Upload one or more PDF or DOCX documents.
2. Select whether to enable AWS Textract OCR.
3. Select whether to use Textract table extraction.
4. Set the chunk size.
5. Set the chunk overlap.
6. Select a chunking strategy.
7. Select the number of retrieved chunks.
8. Click "Extract documents and build / rebuild FAISS index".
9. Enter a question.
10. Click "Ask Ollama".

## Dynamic chunking

Chunk size is measured in characters in this project.

For example:

- Chunk size 500: smaller chunks.
- Chunk size 900: medium-sized chunks.
- Chunk size 1500: larger chunks.

Chunk overlap repeats some characters from the previous chunk
to preserve context across chunk boundaries.

After changing chunk size, overlap, or strategy, rebuild the
FAISS index. The existing index does not automatically change.

## Important limitations

- The FAISS index is stored in Streamlit session memory.
  It is not a persistent database.
- Synchronous Textract calls are used for individual images
  and rendered PDF pages. This is intended for small learning
  documents, not very large production workloads.
- Textract table reconstruction is a simple representation.
  Complex merged cells and multiple tables may need more
  advanced relationship handling.
- DOCX page numbers are not reliably available through
  python-docx, so DOCX sources are identified by paragraph,
  table, or image metadata.
- The structure-aware strategy is a basic table-aware approach,
  not a complete semantic or layout-aware chunking algorithm.