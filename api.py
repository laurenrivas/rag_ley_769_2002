import os
import time
import io
import random
import docx
from typing import List
from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel
import psycopg2
from psycopg2.extras import execute_values
from google import genai
from google.genai import types
from pypdf import PdfReader
from dotenv import load_dotenv
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

# Configuración inicial
load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
DATABASE_URL = os.getenv("DATABASE_URL")

EMBEDDING_MODEL = "gemini-embedding-001"
GENERATION_MODEL = "gemini-3.5-flash-lite" 

api = FastAPI(title="RAG Ley 769 de 2002")

@api.get("/", response_class=HTMLResponse)
async def read_index():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()

# Modelo para recibir la pregunta en /ask
class PreguntaRequest(BaseModel):
    pregunta: str

def get_db_connection():
    return psycopg2.connect(DATABASE_URL)

def chunk_text(text: str, max_words: int = 500, overlap: int = 100) -> List[str]:
    """
    Dividimos el texto en fragmentos de 500 palabras con solapamiento de 100.
    """
    words = text.split()
    chunks = []
    step = max_words - overlap
    for i in range(0, len(words), step):
        chunk = " ".join(words[i:i + max_words])
        if len(chunk.strip()) > 10:
            chunks.append(chunk)
    return chunks

def get_embedding(text: str, task_type: str) -> List[float]:
    """Genera el embedding con manejo de errores 429 (Rate Limit)"""
    for intento in range(5):
        try:
            response = client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=text,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=768
                )
            )
            return response.embeddings[0].values
        except Exception as e:
            if "429" in str(e) or "quota" in str(e).lower():
                wait_time = (2 ** intento) + random.uniform(0, 1)
                print(f"Límite alcanzado. Esperando {wait_time:.2f} segundos...")
                time.sleep(wait_time)
            else:
                raise HTTPException(status_code=500, detail=str(e))
    raise HTTPException(status_code=500, detail="Fallo al generar embedding tras varios intentos.")

@api.post("/save-document")
async def save_document(file: UploadFile = File(...)):
    extensiones_permitidas = (".pdf", ".docx", ".txt")
    if not file.filename.lower().endswith(extensiones_permitidas):
        raise HTTPException(status_code=400, detail="Solo se admiten archivos PDF, DOCX o TXT.")
    
    print(f"Recibido archivo: {file.filename}")
    contenido = await file.read()
    texto_completo = ""

    try:
        if file.filename.lower().endswith(".pdf"):
            reader = PdfReader(io.BytesIO(contenido))
            for page in reader.pages:
                texto_completo += page.extract_text() + "\n"
                
        elif file.filename.lower().endswith(".docx"):
            doc = docx.Document(io.BytesIO(contenido))
            for paragraph in doc.paragraphs:
                texto_completo += paragraph.text + "\n"
                
        elif file.filename.lower().endswith(".txt"):
            texto_completo = contenido.decode("utf-8", errors="ignore")
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al leer el archivo: {str(e)}")

    if not texto_completo.strip():
        raise HTTPException(status_code=400, detail="No se pudo extraer texto del documento.")

    chunks = chunk_text(texto_completo)
    print(f"Documento dividido en {len(chunks)} fragmentos.")
    
    conn = get_db_connection()
    cur = conn.cursor()
    
    for i, chunk in enumerate(chunks):
        print(f"Procesando chunk {i+1}/{len(chunks)}...")
        time.sleep(4) # Pausa para respetar el límite de Gemini
        
        vector = get_embedding(chunk, task_type="RETRIEVAL_DOCUMENT")
        
        cur.execute(
            """INSERT INTO chunks (documento, articulo, contenido, embedding) 
               VALUES (%s, %s, %s, %s)""",
            (file.filename, f"Fragmento_{i}", chunk, vector)
        )
    
    conn.commit()
    cur.close()
    conn.close()
    
    print("¡Documento guardado exitosamente en la base de datos!")
    return {"mensaje": f"Documento procesado. {len(chunks)} fragmentos guardados."}

@api.post("/ask")
async def ask_question(req: PreguntaRequest):
    query_vector = get_embedding(req.pregunta, task_type="RETRIEVAL_QUERY")
    
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """SELECT contenido, documento, articulo 
           FROM chunks 
           ORDER BY embedding <=> %s::vector 
           LIMIT 5""",
        (str(query_vector),)
    )
    resultados = cur.fetchall()
    cur.close()
    conn.close()
    
    if not resultados:
        return {"respuesta": "No hay documentos en la base de datos para buscar."}
    
    contexto = ""
    for res in resultados:
        contexto += f"[{res[1]} - {res[2]}]:\n{res[0]}\n\n"
    
    # PROMPT anti-alusinaciones
    system_prompt = """Eres un asistente de consulta documental preciso y objetivo especializado en la Ley 769 de 2002 (Código Nacional de Tránsito de Colombia).
Tu única fuente de verdad es el bloque de CONTEXTO proporcionado junto a la pregunta del usuario.

Reglas estrictas:
1. Responde EXCLUSIVAMENTE usando la información presente en el CONTEXTO. No utilices conocimiento externo ni hagas suposiciones.
2. Si el CONTEXTO no contiene información suficiente para responder la pregunta, responde exactamente: "No encuentro información suficiente en los documentos cargados para responder a esa pregunta."
3. Cita el nombre del documento y el artículo de origen al final de cada afirmación relevante (ej. [Fuente: Ley_769.pdf - Fragmento_111]).
4. Si el CONTEXTO tiene fragmentos contradictorios (por ejemplo, una ley que modifica a otra), señala la contradicción explícitamente sin elegir un bando, o menciona cuál es la más reciente si el texto lo indica.
5. Mantén las respuestas claras, directas y en el mismo idioma en que preguntó el usuario."""

    prompt = f"""{system_prompt}

Contexto:
{contexto}

Pregunta: {req.pregunta}

Respuesta:"""

    print("Generando respuesta con Gemini...")
    response = client.models.generate_content(
        model=GENERATION_MODEL,
        contents=prompt,
    )
    
    print("Respuesta generada.")
    return {
        "respuesta": response.text,
        "fragmentos_recuperados": [{"documento": r[1], "articulo": r[2], "texto": r[0][:200]+"..."} for r in resultados]
    }