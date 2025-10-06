# MAIN FLASK APP ONTAINING ALL IMPLEMENTATION TO GCLOUDRUN

import os
import io
from flask import Flask, render_template, request, jsonify, send_file, abort
from flask_cors import CORS
from flask_socketio import SocketIO, emit
from werkzeug.utils import secure_filename
from j2t import convert
from google.cloud import storage
from uuid import uuid4
from my_prompts import MAIN_AGENT_SYSTEM_PROMPT
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Command

from mainAgent import compilar_agente, tool_dictionary

agent = compilar_agente()

# --- Configuration ---
# Define the directory where uploaded files will be temporarily stored
UPLOAD_FOLDER = 'data'
# Set of allowed file extensions (adjust as needed for your application)
ALLOWED_EXTENSIONS = {'csv'} 
LOCAL_FILES = False

BUCKET_NAME = "meu-jukebox-instances"
BUCKET_URL = "https://storage.googleapis.com/meu-jukebox-instances/agente/"
storage_client = storage.Client()
bucket = storage_client.bucket(BUCKET_NAME)
TEMP_FOLDER = 'temp_chunks/'
FINAL_FOLDER = 'agente/'

data_file = ""

# Ensure the upload directory exists
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app = Flask(__name__)
app.config['SECRET_KEY'] = 'vfdsgq4gq34qfasdvdasrat546w4576yhsdfbxcvjfuloimshadf47hafoa'
CORS(app)
socketio = SocketIO(app)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024 

def allowed_file(filename):
    """Checks if a file extension is allowed."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def trim_string_between(html_insert, start, end):
    # Trims the html created from j2t report, removing headers and footer and maintaining only the inserted part
    sindex = html_insert.find(start) + len(start)
    t1 = html_insert[sindex:]
    eindex = t1.find(end)
    t1[:eindex]
    return t1[:eindex]

def push_global_notification(event):
    # This function can be called from any part of your Flask app
    for t in event['data']['output'].tool_calls:
        tool_name = t['name']
        if tool_dictionary.get(tool_name):
            tool_name = tool_dictionary.get(tool_name)
        message = f"Satus: {tool_name}"
        print(message)
        with app.app_context():
            socketio.emit('new_notification', {'data': message})

@app.get("/")
def index_get():
    return render_template("base.html")

@socketio.on('connect')
def handle_connect():
    print('Client connected')

@socketio.on('notification_request') # Example of a client request
def handle_notification_request(json):
    print('Received request: ' + str(json))
    # Logic to generate or fetch notification
    emit('new_notification', {'data': 'New Message from Server!'}, broadcast=False)

thread_id = None

@app.post("/stream_predict")
async def stream_predict():
    global thread_id, agent
    post = request.get_json()
    msg = post.get("message")
    file_name = post.get("file_name")
    report = post.get("report")
    print("User:", msg)

    if file_name: #FRESH START WITH FILE
        thread_id = uuid4().hex
        config = {"configurable": {"thread_id": thread_id}}
        state = {
                "messages": [SystemMessage(content=MAIN_AGENT_SYSTEM_PROMPT)],
                "datafile_name": file_name
                }
        async for event in agent.astream_events(state, config=config, version="v2", stream_mode="custom"):
            if event['event'] == 'on_chat_model_end':
                push_global_notification(event)
            last_result = event
    else: #No data file (msg)
        if thread_id:
            config = {"configurable": {"thread_id": thread_id}}
            state = agent.get_state(config)
            if state.values['messages'][-1].tool_calls: #IF INTERRUPTED -> RESUME
                async for event in agent.astream_events(Command(resume=msg), config=config, version="v2", stream_mode="custom"):
                    if event['event'] == 'on_chat_model_end':
                        push_global_notification(event)
                    last_result = event
            else: #Not INTERRUPTED -> Goto
                state = {
                    "messages": [HumanMessage(content=msg)]
                    }
                async for event in agent.astream_events(Command(goto="manager_node", update=state), config=config, version="v2", stream_mode="custom"):
                    if event['event'] == 'on_chat_model_end':
                        push_global_notification(event)
                    last_result = event
        else: # FRESH START WITH NO FILE
            thread_id = uuid4().hex
            config = {"configurable": {"thread_id": thread_id}}
            state = {
                "messages": [SystemMessage(content=MAIN_AGENT_SYSTEM_PROMPT)],
                "messages": [HumanMessage(content=msg)]
                }
            async for event in agent.astream_events(Command(goto="manager_node", update=state), config=config, version="v2", stream_mode="custom"):
                if event['event'] == 'on_chat_model_end':
                    push_global_notification(event)
                last_result = event

    # Message comes from diferente places if output is interruption
    if last_result['data']['output']['messages'][-1].tool_calls:
        message = {'answer': last_result['data']['output']['messages'][-1].tool_calls[-1]['args']['prompt']}
    else:
        message = {'answer': last_result['data']['output']['messages'][-1].content}

    return jsonify(message)

@app.route('/upload', methods=['POST'])
def upload_file():
    """Handles file uploads from the frontend."""
    global data_file
    # 1. Check if the 'file' key exists in the request (must match formData.append('file', file) in JS)
    if 'file' not in request.files:
        return jsonify({"error": "No file part ('file' key) in the request"}), 400
    
    file = request.files['file']
    
    # 2. Check if the user submitted an empty form part
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    # 3. Process and save the file
    if file and allowed_file(file.filename):
        # Securely sanitize the filename before saving to prevent directory traversal attacks
        filename = secure_filename(file.filename)
                
        if LOCAL_FILES:
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            try:
                # Save the file to the configured UPLOAD_FOLDER
                file.save(filepath)
                #send file to chatbot
                data_file = filepath
                # Successful response
                return jsonify({
                    "message": f"File '{filename}' successfully uploaded and saved.",
                    "filename": filename,
                    "size_bytes": file.content_length or "unknown"
                }), 200
            except Exception as e:
                # Catch file system errors
                print(f"Error saving file: {e}")
                return jsonify({"error": f"Internal server error during save: {str(e)}"}), 500
        else:
            try:
                bucket = storage_client.bucket(BUCKET_NAME)
                blob = bucket.blob('agente/df_data.csv')
                # Upload the file stream directly to GCS
                blob.upload_from_file(file.stream, content_type=file.content_type)
                data_file = BUCKET_URL + filename
                # Successful response
                return jsonify({
                    "message": f"File '{filename}' successfully uploaded and saved as 'df_data.csv'.",
                    "filename": filename,
                    "size_bytes": file.content_length or "unknown"
                }), 200
            except Exception as e:
                # Catch file system errors
                print(f"Error saving file: {e}")
                return jsonify({"error": f"Internal server error during save: {str(e)}"}), 500
    # 4. Handle disallowed file types
    return jsonify({"error": "File type not allowed"}), 400

@app.route('/upload_chunk', methods=['POST'])
def upload_chunk():
    """Handles individual file chunk uploads."""
    
    file_chunk = request.files.get('file_chunk')
    if not file_chunk:
        return jsonify({"error": "No file chunk provided"}), 400
    
    # Retrieve chunk metadata
    upload_id = request.form.get('upload_id')
    filename = request.form.get('filename')
    chunk_index = int(request.form.get('chunk_index'))
    total_chunks = int(request.form.get('total_chunks'))
    
    if not all([upload_id, filename, chunk_index is not None, total_chunks]):
        return jsonify({"error": "Missing chunk metadata"}), 400

    try:
        bucket = storage_client.bucket(BUCKET_NAME)
        
        # 1. Save the chunk to GCS
        temp_blob_name = f"{TEMP_FOLDER}{upload_id}/chunk_{chunk_index}"
        temp_blob = bucket.blob(temp_blob_name)
        
        # Upload the file stream directly to the temporary GCS blob
        temp_blob.upload_from_file(file_chunk.stream, content_type=file_chunk.content_type)
        
        # 2. Check for Completion
        if chunk_index + 1 == total_chunks:
            
            # --- FINAL STEP: REASSEMBLE THE FILE ---
            
            # Get all temporary chunk blob names, sorted by index
            source_blob_names = [f"{TEMP_FOLDER}{upload_id}/chunk_{i}" for i in range(total_chunks)]
            source_blobs = [bucket.blob(name) for name in source_blob_names]
            
            # The destination blob for the final, reassembled file
            final_blob_name = f"{FINAL_FOLDER}{'df_data.csv'}"
            final_blob = bucket.blob(final_blob_name)
            
            # Use GCS compose to combine all chunks into the final file
            final_blob.compose(source_blobs)
            
            # Delete the temporary chunk blobs
            bucket.delete_blobs(source_blob_names)
            
            # 3. Successful Final Response
            # The data_file is the GCS URL now
            global data_file
            data_file = BUCKET_URL + 'df_data.csv' # Assuming BUCKET_URL is defined
            
            return jsonify({
                "status": "completed",
                "message": f"File 'df_data.csv' reassembled and saved.",
                "filename": filename,
            }), 200
        
        # 4. Successful Chunk Response
        return jsonify({
            "status": "chunk_received",
            "chunk_index": chunk_index
        }), 202 # Accepted
        
    except Exception as e:
        print(f"Error during chunk upload or composition: {e}")
        return jsonify({"error": f"Server error processing chunk: {str(e)}"}), 500

@app.post("/get_report")
def get_report():
    try:
        # 'r' stands for read mode. 'utf-8' is a common and safe text encoding.
        with open('report.md', 'r', encoding='utf-8') as file:
            # .read() reads the entire file content into a single string
            markdown_content = file.read()
            return jsonify({"report": markdown_content}), 200
    except FileNotFoundError:
        print(f"Error: File not found at 'report.md'")
        return jsonify({"error": "File not found at 'report.md'"}), 400
    except Exception as e:
        print(f"An error occurred: {e}")
        return jsonify({"error": f"An error occurred: {e}"}), 400

@app.post("/get_state")
def get_state():
    try:
        state = agent.get_state(config={"configurable": {"thread_id": thread_id}})
        values = state.values
        messages = {}
        for index, message in enumerate(state.values['messages']):
            if index < 10:
                index = "0" + str(index)
            else:
                index = str(index)
            content = message.to_json()['kwargs']
            if message.type == 'tool':
                content['tool_name'] = content.pop('name')
            messages[index + "-" + message.type.upper() + " MESSAGE"] = content
        values['messages'] = messages
        html_insert = convert(values)
        html_insert = trim_string_between(html_insert, "</nav>\n\n</head>\n<body>\n", "<script>")
        html_insert_list = html_insert.split("\n")
        return jsonify({"state": html_insert_list})
    except Exception as e:
        print(f"An error occurred: {e}")
        return jsonify({"error": f"An error occurred: {e}"}), 400
    
@app.post("/get_charts")
def get_charts():
    try:
        state = agent.get_state(config={"configurable": {"thread_id": thread_id}})
        values = state.values
        if 'files' in values:
            files = values['files']
        else:
            files = []
        return jsonify({"charts": files})
    except Exception as e:
        print(f"An error occurred: {e}")
        return jsonify({"error": f"An error occurred: {e}"}), 400

@app.route('/download-md', methods=['GET'])
def download_file():
    """Downloads a file from GCS and serves it as an attachment."""
    try:
        bucket = storage_client.bucket(BUCKET_NAME)
        blob = bucket.blob("agente/report.md")
        
        # Download the file contents into an in-memory byte buffer
        file_bytes = blob.download_as_bytes()
        
        # Create an in-memory binary stream from the bytes
        file_stream = io.BytesIO(file_bytes)
        
        # Use Flask's send_file to stream the content to the user
        return send_file(
            file_stream,
            mimetype='text/markdown',  # Correct MIME type for .md
            as_attachment=True,
            download_name="report.md"
        )
    except Exception as e:
        print(f"An error occurred: {e}")
        # Return a 404 Not Found error if the file doesn't exist or permissions are an issue
        return abort(404, description="File not found or an error occurred during download.")

if __name__ == "__main__":
    #app.run(debug=True)
    socketio.run(app, debug=True)