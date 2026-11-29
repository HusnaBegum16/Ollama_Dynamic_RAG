
import io
import os
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List

import fitz
import pdfplumber
import pytesseract
import streamlit as st
from PIL import Image
from dotenv import load_dotenv
from docx import Document as DocxDocument

from langchain_core.documents import Document
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_community.vectorstores import FAISS

# ============================================================
# 1. CONFIGURATION
# ============================================================

load_dotenv()

CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL", "llama3.2")
EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
TOP_K = int(os.getenv("DEFAULT_TOP_K", "4"))

# Change this if Tesseract is installed elsewhere.
TESSERACT_EXE = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

if Path(TESSERACT_EXE).exists():
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_EXE


# ============================================================
# 2. TEXT CLEANING
# ============================================================

def clean_text(text: str) -> str:

    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def rows_to_text(rows: List[List[Any]]) -> str:

    lines = []

    for row in rows:

        cells = [
            clean_text(str(cell or "").replace("\n", " "))
            for cell in row
        ]

        if any(cells):
            lines.append(" | ".join(cells))

    return "\n".join(lines)


# ============================================================
# 3. PDF EXTRACTION
# ============================================================

def extract_pdf(
    file_bytes: bytes,
    filename: str,
    use_ocr: bool,
    use_tables: bool,
    ocr_language: str
) -> List[Document]:

    docs = []

    pdf = fitz.open(
        stream=file_bytes,
        filetype="pdf"
    )

    tables_by_page = {}

    # Extract PDF tables
    if use_tables:

        try:

            with pdfplumber.open(
                io.BytesIO(file_bytes)
            ) as plumber_pdf:

                for page_no, page in enumerate(
                    plumber_pdf.pages,
                    start=1
                ):

                    tables = []

                    for table in page.extract_tables() or []:

                        text = rows_to_text(table)

                        if text:
                            tables.append(text)

                    if tables:
                        tables_by_page[page_no] = tables

        except Exception as exc:
            st.warning(f"PDF table extraction warning: {exc}")

    # Extract text page by page
    for page_no, page in enumerate(pdf, start=1):

        text = clean_text(
            page.get_text("text") or ""
        )

        # Normal selectable PDF text
        if text:

            docs.append(
                Document(
                    page_content=text,
                    metadata={
                        "source": filename,
                        "page": page_no,
                        "content_type": "pdf_text",
                        "extraction_method": "PyMuPDF"
                    }
                )
            )

        # OCR scanned PDF pages
        elif use_ocr:

            pix = page.get_pixmap(
                matrix=fitz.Matrix(2, 2),
                alpha=False
            )

            image = Image.frombytes(
                "RGB",
                [pix.width, pix.height],
                pix.samples
            )

            ocr_text = clean_text(
                pytesseract.image_to_string(
                    image,
                    lang=ocr_language
                )
            )

            if ocr_text:

                docs.append(
                    Document(
                        page_content=ocr_text,
                        metadata={
                            "source": filename,
                            "page": page_no,
                            "content_type": "pdf_ocr",
                            "extraction_method": "Tesseract"
                        }
                    )
                )

        # Keep tables as separate documents
        for table_no, table_text in enumerate(
            tables_by_page.get(page_no, []),
            start=1
        ):

            docs.append(
                Document(
                    page_content=table_text,
                    metadata={
                        "source": filename,
                        "page": page_no,
                        "content_type": "pdf_table",
                        "table_number": table_no,
                        "extraction_method": "pdfplumber"
                    }
                )
            )

    pdf.close()

    return docs


# ============================================================
# 4. DOCX EXTRACTION
# ============================================================

def extract_docx(
    file_bytes: bytes,
    filename: str,
    use_ocr: bool,
    ocr_language: str
) -> List[Document]:

    docs = []

    doc = DocxDocument(
        io.BytesIO(file_bytes)
    )

    # Extract paragraphs
    paragraphs = []

    for p in doc.paragraphs:

        text = clean_text(p.text)

        if text:

            style = getattr(p.style, "name", "") or ""

            if (
                "heading" in style.lower()
                or style.lower() == "title"
            ):

                paragraphs.append(f"\n{text}\n")

            else:

                paragraphs.append(text)

    if paragraphs:

        docs.append(
            Document(
                page_content="\n\n".join(paragraphs),
                metadata={
                    "source": filename,
                    "content_type": "docx_text",
                    "extraction_method": "python-docx"
                }
            )
        )

    # Extract DOCX tables
    for table_no, table in enumerate(
        doc.tables,
        start=1
    ):

        table_text = rows_to_text(
            [
                [cell.text for cell in row.cells]
                for row in table.rows
            ]
        )

        if table_text:

            docs.append(
                Document(
                    page_content=table_text,
                    metadata={
                        "source": filename,
                        "content_type": "docx_table",
                        "table_number": table_no,
                        "extraction_method": "python-docx"
                    }
                )
            )

    # Extract embedded images and OCR them
    if use_ocr:

        with zipfile.ZipFile(
            io.BytesIO(file_bytes)
        ) as archive:

            images = [
                name
                for name in archive.namelist()
                if name.startswith("word/media/")
                and not name.endswith("/")
            ]

            for image_no, image_name in enumerate(
                images,
                start=1
            ):

                try:

                    image = Image.open(
                        io.BytesIO(
                            archive.read(image_name)
                        )
                    ).convert("RGB")

                    text = clean_text(
                        pytesseract.image_to_string(
                            image,
                            lang=ocr_language
                        )
                    )

                    if text:

                        docs.append(
                            Document(
                                page_content=text,
                                metadata={
                                    "source": filename,
                                    "content_type": "image_ocr",
                                    "image_number": image_no,
                                    "image_name": Path(image_name).name,
                                    "extraction_method": "Tesseract"
                                }
                            )
                        )

                except Exception as exc:

                    st.warning(
                        f"Could not OCR {image_name}: {exc}"
                    )

    return docs


# ============================================================
# 5. AUTOMATIC DYNAMIC CHUNK SIZE SELECTION
# ============================================================

def choose_settings(
    text: str,
    content_type: str
) -> Dict[str, int]:

    length = len(text)

    # Table content
    if content_type in (
        "pdf_table",
        "docx_table"
    ):

        size = max(
            650,
            min(1500, 850 + length // 30)
        )

        overlap = 0

    # Image OCR content
    elif content_type == "image_ocr":

        size = max(
            400,
            min(850, 500 + length // 40)
        )

        overlap = min(
            60,
            int(size * 0.08)
        )

    # Scanned PDF OCR content
    elif content_type == "pdf_ocr":

        size = max(
            500,
            min(1000, 650 + length // 35)
        )

        overlap = min(
            90,
            int(size * 0.10)
        )

    # Normal text
    else:

        size = max(
            600,
            min(1200, 750 + length // 30)
        )

        overlap = min(
            120,
            int(size * 0.12)
        )

    if length <= size:
        overlap = 0

    return {
        "chunk_size": int(size),
        "overlap": int(overlap)
    }


# ============================================================
# 6. TEXT CHUNKING
# ============================================================

def split_text(
    text: str,
    size: int,
    overlap: int
) -> List[str]:

    text = clean_text(text)

    if not text:
        return []

    if len(text) <= size:
        return [text]

    # Split using paragraph and sentence boundaries
    units = re.split(
        r"(?<=[.!?])\s+|\n{2,}|\n",
        text
    )

    expanded = []

    for unit in [
        u.strip()
        for u in units
        if u.strip()
    ]:

        if len(unit) <= size:

            expanded.append(unit)

        else:

            current = ""

            for word in unit.split():

                candidate = (
                    f"{current} {word}".strip()
                )

                if len(candidate) > size and current:

                    expanded.append(current)
                    current = word

                else:

                    current = candidate

            if current:
                expanded.append(current)

    chunks = []
    current = ""

    for unit in expanded:

        candidate = (
            f"{current}\n{unit}".strip()
            if current
            else unit
        )

        if len(candidate) <= size:

            current = candidate

        else:

            if current:
                chunks.append(current)

            carry = (
                chunks[-1][-overlap:]
                if chunks and overlap
                else ""
            )

            current = (
                f"{carry}\n{unit}".strip()
                if carry
                else unit
            )

            if len(current) > size:
                current = unit

    if current:
        chunks.append(current)

    return chunks


# ============================================================
# 7. TABLE CHUNKING
# ============================================================

def split_table(
    text: str,
    size: int
) -> List[str]:

    rows = [
        row.strip()
        for row in text.splitlines()
        if row.strip()
    ]

    if not rows:
        return []

    if len(text) <= size:
        return [text]

    header = rows[0]
    data_rows = rows[1:]

    chunks = []
    current_rows = []

    current_length = len(header)

    for row in data_rows:

        if (
            current_rows
            and current_length + len(row) + 1 > size
        ):

            chunks.append(
                header + "\n" + "\n".join(current_rows)
            )

            current_rows = []
            current_length = len(header)

        current_rows.append(row)
        current_length += len(row) + 1

    if current_rows:

        chunks.append(
            header + "\n" + "\n".join(current_rows)
        )

    return chunks or split_text(
        text,
        size,
        0
    )


# ============================================================
# 8. DYNAMIC DOCUMENT CHUNKING
# ============================================================

def dynamic_chunk_documents(
    documents: List[Document]
) -> List[Document]:

    result = []

    for doc in documents:

        kind = doc.metadata.get(
            "content_type",
            "text"
        )

        settings = choose_settings(
            doc.page_content,
            kind
        )

        # Table-specific splitting
        if kind in (
            "pdf_table",
            "docx_table"
        ):

            pieces = split_table(
                doc.page_content,
                settings["chunk_size"]
            )

            method = "dynamic_table_row_split"

        # Normal text and OCR splitting
        else:

            pieces = split_text(
                doc.page_content,
                settings["chunk_size"],
                settings["overlap"]
            )

            method = "dynamic_paragraph_sentence_split"

        for number, piece in enumerate(
            pieces,
            start=1
        ):

            metadata = dict(doc.metadata)

            metadata.update({
                "chunk_index": number,
                "chunking_method": method,
                "dynamic_chunk_size": settings["chunk_size"],
                "dynamic_overlap": settings["overlap"],
                "actual_chunk_characters": len(piece)
            })

            result.append(
                Document(
                    page_content=piece,
                    metadata=metadata
                )
            )

    return result


# ============================================================
# 9. STREAMLIT APPLICATION
# ============================================================

st.set_page_config(
    page_title="Local Dynamic RAG",
    page_icon="📚",
    layout="wide"
)

st.title(
    "📚 Local Ollama RAG – Automatic Content-Aware Dynamic Chunking"
)

st.write(
    "AWS-free PDF/DOCX RAG with local extraction, "
    "optional Tesseract OCR, Ollama and FAISS."
)


# ============================================================
# SIDEBAR SETTINGS
# ============================================================

with st.sidebar:

    st.header("Ollama Settings")

    chat_model = st.text_input(
        "Chat model",
        CHAT_MODEL
    )

    embedding_model = st.text_input(
        "Embedding model",
        EMBED_MODEL
    )

    ollama_url = st.text_input(
        "Ollama URL",
        OLLAMA_URL
    )

    top_k = st.slider(
        "Retrieved chunks (top-k)",
        1,
        10,
        TOP_K
    )

    st.divider()

    st.header("Local Extraction")

    use_ocr = st.checkbox(
        "Enable Tesseract OCR for scanned PDFs and DOCX images",
        False
    )

    use_tables = st.checkbox(
        "Extract PDF tables with pdfplumber",
        True
    )

    ocr_language = st.text_input(
        "Tesseract language",
        "eng"
    )


# ============================================================
# DOCUMENT UPLOAD AND INDEXING
# ============================================================

uploaded = st.file_uploader(
    "Upload PDF or DOCX",
    type=["pdf", "docx"]
)

if uploaded and st.button(
    "Extract, dynamically chunk and index",
    type="primary"
):

    try:

        raw = uploaded.getvalue()

        with st.spinner("Extracting document content..."):

            if uploaded.name.lower().endswith(".pdf"):

                extracted = extract_pdf(
                    raw,
                    uploaded.name,
                    use_ocr,
                    use_tables,
                    ocr_language
                )

            else:

                extracted = extract_docx(
                    raw,
                    uploaded.name,
                    use_ocr,
                    ocr_language
                )

        if not extracted:

            st.error(
                "No content extracted. Enable OCR for scanned documents or check the file."
            )

        else:

            with st.spinner("Applying automatic dynamic chunking..."):

                chunks = dynamic_chunk_documents(
                    extracted
                )

            if not chunks:

                st.error("No chunks were created.")

            else:

                with st.spinner("Creating Ollama embeddings and FAISS index..."):

                    embeddings = OllamaEmbeddings(
                        model=embedding_model,
                        base_url=ollama_url
                    )

                    store = FAISS.from_documents(
                        chunks,
                        embeddings
                    )

                st.session_state["vector_store"] = store
                st.session_state["chunks"] = chunks

                counts = {}

                for chunk in chunks:

                    kind = chunk.metadata.get(
                        "content_type",
                        "unknown"
                    )

                    counts[kind] = (
                        counts.get(kind, 0) + 1
                    )

                c1, c2, c3 = st.columns(3)

                c1.metric(
                    "Extracted sections",
                    len(extracted)
                )

                c2.metric(
                    "Created chunks",
                    len(chunks)
                )

                c3.metric(
                    "Content types",
                    len(counts)
                )

                st.success(
                    "Document indexed successfully."
                )

                st.write("Chunks by content type:")

                st.json(counts)

                # Inspect generated chunks
                with st.expander("Inspect generated chunks"):

                    for i, chunk in enumerate(
                        chunks,
                        start=1
                    ):

                        st.markdown(
                            f"**Chunk {i}** | "
                            f"`{chunk.metadata.get('content_type')}` | "
                            f"target {chunk.metadata.get('dynamic_chunk_size')} chars | "
                            f"overlap {chunk.metadata.get('dynamic_overlap')} | "
                            f"actual {chunk.metadata.get('actual_chunk_characters')} chars"
                        )

                        st.caption(
                            f"Method: {chunk.metadata.get('chunking_method')} | "
                            f"Page: {chunk.metadata.get('page', 'N/A')}"
                        )

                        st.text(
                            chunk.page_content[:1800]
                        )

                        st.divider()

    except pytesseract.TesseractNotFoundError:

        st.error(
            "Tesseract not found. Install Tesseract OCR or disable the OCR option."
        )

    except Exception as exc:

        st.exception(exc)


# ============================================================
# 10. QUESTION ANSWERING
# ============================================================

st.subheader("Ask Questions")

if "vector_store" not in st.session_state:

    st.info(
        "Upload and index a document before asking questions."
    )

else:

    question = st.text_input(
        "Enter your question"
    )

    if st.button("Generate answer") and question.strip():

        try:

            # Retrieve relevant chunks
            docs = st.session_state[
                "vector_store"
            ].similarity_search(
                question,
                k=top_k
            )

            context = "\n\n".join(
                f"[Source: {d.metadata.get('source', 'Unknown')}; "
                f"page: {d.metadata.get('page', 'N/A')}; "
                f"type: {d.metadata.get('content_type', 'unknown')}]\n"
                f"{d.page_content}"
                for d in docs
            )

            prompt = f"""
Answer using only the document context.

If the answer is not in the context, say the document
does not provide enough information.

Do not invent facts.

CONTEXT:
{context}

QUESTION:
{question}

ANSWER:
"""

            with st.spinner(
                "Ollama is generating an answer..."
            ):

                llm = ChatOllama(
                    model=chat_model,
                    base_url=ollama_url,
                    temperature=0
                )

                response = llm.invoke(prompt)

            st.markdown("### Answer")

            st.write(response.content)

            # Display retrieved chunks
            with st.expander("View retrieved chunks"):

                for i, d in enumerate(
                    docs,
                    start=1
                ):

                    st.markdown(
                        f"**Retrieved chunk {i} — "
                        f"{d.metadata.get('content_type')}**"
                    )

                    st.write(d.page_content)

        except Exception as exc:

            st.error(
                "Could not generate answer. "
                "Check Ollama and installed models."
            )

            st.exception(exc)
