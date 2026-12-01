```markdown
# Sistema RAG - Ley 769 de 2002 (Código Nacional de Tránsito)

Este proyecto implementa un sistema de Generación Aumentada por Recuperación (RAG) para responder preguntas en lenguaje natural sobre la Ley 769 de 2002 de Colombia, citando los fragmentos exactos de la ley y evitando alucinaciones del modelo.

# Tecnologías utilizadas
- **Base de datos:** PostgreSQL con la extensión `pgvector` (desplegado en Docker).
- **Modelo de Embeddings:** Gemini (`gemini-embedding-001`) de Google.
- **Modelo Generativo:** Gemini (`gemini-3.5-flash-lite`).
- **Backend:** Python con FastAPI y Uvicorn.
- **Frontend:** Interfaz web tipo chat (HTML, CSS y JavaScript nativo).

# Requisitos previos
- Tener instalado Docker Desktop y asegurarse de que esté corriendo.
- Tener instalado Python 3.10 o superior.
- Obtener una API Key gratuita de Google AI Studio.

# Instalación y ejecución

Sigue estos pasos para levantar el sistema en tu máquina local:

**1. Clonar el repositorio e ingresar a la carpeta:**
```bash
git clone https://github.com/laurenrivas/rag_ley_769_2002.git
cd rag_ley_769_2002
```

**2. Crear un archivo `.env` en la raíz del proyecto:**
Crea un archivo llamado `.env` y pega las siguientes variables (reemplaza el valor de la API Key con la tuya):
```env
GEMINI_API_KEY=tu_api_key_aqui_sin_comillas
DATABASE_URL=postgresql://raguser:ragpass@localhost:5432/transito_rag
```

**3. Instalar las dependencias de Python:**
```bash
pip install -r requirements.txt
```

**4. Levantar la base de datos (Docker):**
```bash
docker compose up -d
```

**5. Ejecutar la aplicación:**
```bash
uvicorn api:api --reload
```

**6. Abrir en el navegador:**
Entra a `http://127.0.0.1:8000/` para acceder a la interfaz gráfica del chat.

---

# Cómo probar el sistema

1. En la interfaz web, haz clic en el botón `+` (adjuntar) y sube un documento de la Ley 769. El sistema admite formatos `.pdf`, `.docx` y `.txt`.
2. Espera a que el sistema procese el documento (la terminal mostrará el progreso, ya que se aplican pausas para respetar los límites de la API gratuita).
3. Una vez guardado, escribe preguntas en el chat, por ejemplo:
   - "¿Cuál es el límite de velocidad en vías urbanas?" (Pregunta directa).
   - "¿Qué sanciones aplican a un conductor que maneja bajo efectos del alcohol y qué ley lo modifica?" (Pregunta combinada).
   - "¿Cuál es la sanción por no pagar el impuesto predial?" (Pregunta fuera de alcance para probar el sistema anti-alucinación).

---

#Decisiones de Diseño (Justificación Técnica)

Para el desarrollo de este sistema se tomaron las siguientes decisiones:

* **Tamaño de fragmento (Chunk Size):** 500 palabras con un solapamiento de 100 palabras. 
  *Justificación:* Los artículos de la Ley 769 suelen ser extensos. Un fragmento de 500 palabras asegura capturar el contexto semántico completo de un artículo sin cortarlo a la mitad. El solapamiento previene la pérdida de información en las referencias cruzadas entre artículos.

* **Métrica de Distancia:** Similitud de coseno (`<=>`).
  *Justificación:* Los embeddings generados por Gemini están normalizados. La distancia de coseno mide la orientación semántica entre vectores, evitando que la longitud del texto (artículos largos vs. cortos) sesgue los resultados de búsqueda.

* **Índice Vectorial:** HNSW (Hierarchical Navigable Small World).
  *Justificación:* Ofrece un mejor equilibrio entre velocidad y exhaustividad (recall) en comparación con IVFFlat. Además, permite actualizaciones incrementales a medida que se insertan nuevos documentos.

* **Manejo de Límites (Rate Limiting):**
  *Justificación:* Se implementó una pausa de 4 segundos (`time.sleep`) durante la ingesta y un mecanismo de reintentos con espera exponencial (backoff) para manejar errores `429 Resource Exhausted` de la capa gratuita de Gemini.

* **Prompt Anti-Alucinación:** 
  *Justificación:* Se diseñó un *System Prompt* estricto con 5 reglas que obligan al modelo a responder únicamente con el contexto recuperado, exigiendo la citación del artículo de la ley y negándose a responder si la información no está en el documento.

---
*Desarrollado como proyecto académico.*
```
