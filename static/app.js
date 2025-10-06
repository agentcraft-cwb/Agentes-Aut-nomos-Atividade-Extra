// Connect to the SocketIO server
const socket = io(); // Defaults to connecting to the server that served the page

// Event listener for a successful connection
socket.on('connect', function() {
    console.log('Connected to server!');
});

class Chatbox {
    constructor() {
        this.args = {
            openButton: document.querySelector('.chatbox__button'),
            chatBox: document.querySelector('.chatbox__support'),
            sendButton: document.querySelector('.send__button'),
            textField: document.querySelector('.chatbox__support input'),
            chatIcon: document.querySelector('#chat-icon')
        }

        this.state = false;
        this.messages = [];

        this.iconPaths = {
            ready: 'https://storage.googleapis.com/meu-jukebox-instances/agente/chat-bot.gif', // Original icon
            thinking: 'https://storage.googleapis.com/meu-jukebox-instances/agente/thinking.gif' // Your loading/thinking icon
        };
    }

    display() {
        const {openButton, chatBox, sendButton} = this.args;

        openButton.addEventListener('click', () => this.toggleState(chatBox))
        sendButton.addEventListener('click', () => this.onSendButton(chatBox))

        const node = chatBox.querySelector('input');
        node.addEventListener("keyup", ({key}) => {
            if (key === "Enter") {
                this.onSendButton(chatBox)
            }
        })
    }

    toggleState(chatbox) {
        this.state = !this.state;

        // show or hides the box
        if(this.state) {
            chatbox.classList.add('chatbox--active')
        } else {
            chatbox.classList.remove('chatbox--active')
        }
    }

    toggleStateOn() {
        this.state = true;
        const elemento = document.querySelector('.chatbox__support')
        elemento.classList.add('chatbox--active')
    }

    setLoadingState(isThinking) {
        const { sendButton, textField, chatIcon } = this.args;
        
        // 1. Disable/Enable the elements
        sendButton.disabled = isThinking;
        textField.disabled = isThinking;

        // 2. Change the icon image
        if (isThinking) {
            chatIcon.src = this.iconPaths.thinking;
        } else {
            chatIcon.src = this.iconPaths.ready;
        }
    }

    async onSendButton(chatbox) {
        var textField = chatbox.querySelector('input');
        let text1 = textField.value;
        const filename = ""
        
        // Use the disabled check from the original logic for immediate UI feedback
        if (chatbox.querySelector('.send__button').disabled || text1 === "") {
             return;
        }

        // Clear input field immediately
        textField.value = '';
    
        // Delegate the core logic to the new reusable method
        await this.processMessage(text1, "User", chatbox, filename);
    }

    async processMessage(userText, user_name, chatbox, filename) {
        // Find the send button to disable/enable it for status indication
        const sendButton = chatbox.querySelector('.send__button');
        
        // A temporary way to prevent rapid, multiple messages (though typically disabled on the button)
        if (sendButton.disabled) {
            console.warn("Attempted to send a message while a request is pending.");
            return;
        }
        // 1. Add user message
        this.setLoadingState(true); 
        let msg1 = { name: user_name, message: userText };
        this.messages.push(msg1);
        this.updateChatText(chatbox);

        try {
            // 2. Await the response from the external function (assuming getChatbotResponse is available)
            const htmlResponse = await getChatbotResponse(userText, filename);
            const htmlReport = await get_report()
            const htmlState = await get_state()
            const images = await get_charts()

            // 3. Add the chatbot's response
            let msg2 = { name: "Bic", message: htmlResponse };
            this.messages.push(msg2);
            this.updateChatText(chatbox);

            updateReportArea(htmlReport)
            updateStatetArea(htmlState)
            updateCharttArea(images)

            toggleStateReportsOn()

        } catch (error) {
            console.error('External Message Error:', error);
            // Add a friendly error message
            let msg2 = { name: "Bic", message: "There was a problem processing your request." };
            this.messages.push(msg2);
            this.updateChatText(chatbox);
        } finally { 
            this.setLoadingState(false);             
        }
    }

    updateChatText(chatbox) {
        var html = '';
        this.messages.slice().reverse().forEach(function(item, index) {
            if (item.name === "Bic")
            {
                html += '<div class="messages__item messages__item--visitor">' + item.message + '</div>'
            }
            else
            {
                html += '<div class="messages__item messages__item--operator">' + item.message + '</div>'
            }
          });

        const chatmessage = chatbox.querySelector('.chatbox__messages');
        chatmessage.innerHTML = html;
    }

    async sendExternalMessage(text, user_name, filename) {
        // 1. Get the chatbox element (since it's not passed as an argument here)
        const chatbox = this.args.chatBox;
        
        // 2. Perform the message processing
        await this.processMessage(text, user_name, chatbox, filename);
        
        // Optional: Open the chatbox if it's closed
        if (!this.state) {
            this.toggleState(chatbox);
        }
    }
}

/**
 * Sends the user's message to the backend and returns the processed HTML answer.
 * @param {string} userMessage The text message to send.
 * @returns {Promise<string>} A promise that resolves with the chatbot's HTML response.
 */

async function getChatbotResponse(userMessage, filename) {
    // NOTE: Ensure $SCRIPT_ROOT is defined globally or passed as an argument if necessary.
    const url = $SCRIPT_ROOT + '/stream_predict'; 
    
    try {
        const response = await fetch(url, {
            method: 'POST',
            body: JSON.stringify({ message: userMessage, file_name: filename }),
            mode: 'cors',
            headers: {
                'Content-Type': 'application/json'
            },
        });

        if (!response.ok) {
            // Handle HTTP errors (e.g., 404, 500)
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.json();
        
        // Use the marked library to convert markdown to HTML
        let htmlContent = marked.parse(data.answer);
        
        return htmlContent;

    } catch (error) {
        console.error('API Error:', error);
        // Return a default error message as HTML
        return `<div>There was a problem getting the message: ${error.message}</div>`;
    }
}

const chatbox = new Chatbox();
chatbox.display();

// Event listener for the 'new_notification' event
socket.on('new_notification', function(msg) {
    console.log('Notification received:', msg);
    const messageElement = document.getElementById('notifications');
    messageElement.textContent = `${msg.data}`;
});

//----------------------------------------------------------------------------------
// DROPBOX
// DOM Elements
const dropZone = document.getElementById('drop-zone');
const resultsDiv = document.getElementById('results');
const fileNameElement = document.getElementById('file-name');
const fileContentElement = document.getElementById('file-content');
const browseButton = document.getElementById('browse-btn'); // Reference the button by ID

// --- Drag/Drop Handlers (Unchanged) ---
/**
 * Prevents the default browser handling (which opens the file) and applies drag styles.
 */
function handleDragOver(event) {
    event.preventDefault(); // Crucial: prevents the browser from loading the file instead of allowing the drop
    dropZone.classList.add('border-indigo-600', 'bg-indigo-100');
    dropZone.classList.remove('border-gray-300', 'bg-indigo-50');
}

/**
 * Reverts the visual style when the drag operation leaves the zone.
 */
function handleDragLeave(event) {
    dropZone.classList.remove('border-indigo-600', 'bg-indigo-100');
    dropZone.classList.add('border-gray-300', 'bg-indigo-50');
}

/**
 * Processes the dropped files.
 */
function handleDrop(event) {
    event.preventDefault(); // Prevents browser from navigating to the dropped file
    handleDragLeave(event); // Reset visual style
    
    // Access the FileList object
    const files = event.dataTransfer.files;
    
    if (files.length > 0) {
        // Pass the first file to the file processing function
        processFile(files[0]);
    }
}

// --- File Input Handler (Unchanged) ---

/**
 * Processes files selected via the file input dialog.
 */
function handleFileSelect(event) {
    const files = event.target.files;
    if (files.length > 0) {
        processFile(files[0]);
    }
}


// --- File Processing Logic (Modified for async upload) ---

/**
 * Reads and displays information about the given file, then uploads it.
 * @param {File} file The file object to process.
 */
async function processFile(file) {
    // Disable interactions during processing and upload
    browseButton.disabled = true;
    dropZone.classList.add('pointer-events-none', 'opacity-50'); // Lock drop zone

    // Update the display area
    resultsDiv.classList.remove('hidden');
    fileNameElement.textContent = `Name: ${file.name} | Size: ${file.size} bytes | Type: ${file.type}`;
    fileContentElement.textContent = 'Processing file content and preparing for upload... PLEASE WAIT';

    

    try {
        // 1. Read the file content (optional preview)
        const reader = new FileReader();
        
        const contentPromise = new Promise((resolve, reject) => {
            reader.onload = (e) => resolve(e.target.result);
            reader.onerror = reject;
            // Read as text for preview, but you would use readAsArrayBuffer for large binary files
            reader.readAsText(file); 
        });
        
        const content = await contentPromise;
        const snippet = content.substring(0, 500);
        
        
        // 2. Upload the file
        
        fileContentElement.textContent = `\nPreview Snippet:\n${snippet}\n\n---`;
        fileContentElement.textContent = `\n📤 Starting chunked upload... PLEASE WAIT...\n`+ fileContentElement.textContent;
        const uploadResult = await uploadFileInChunks(file); // Changed from uploadFileToServer

        // 3. Display server response and hide drop area
        fileContentElement.textContent = `✅ Upload Successful!\nServer Response: ${JSON.stringify(uploadResult, null, 2)}`;
        toggleStateDropBoxOff()

        // 4. Launch chat bot
        const filename = uploadResult.filename;
        const welcomeText = `I have just noticed you have uploaded the file ${filename}. Please give me a minute to analyse the file.`;
        chatbox.sendExternalMessage(welcomeText, "Bic", filename);
        chatbox.toggleStateOn(chatbox)

    } catch (error) {
        // Display error message
        fileContentElement.textContent = `❌ Upload Failed! \nError: ${error.message || 'Unknown network error'}`;
        console.error('File processing/upload error:', error);
    } finally {
        // Re-enable interactions regardless of success or failure
        browseButton.disabled = false;
        dropZone.classList.remove('pointer-events-none', 'opacity-50');
    }
}

/**
 * Uploads the file object to the backend server using fetch and FormData.
 * @param {File} file The file object to upload.
 */
const CHUNK_SIZE = 30 * 1024 * 1024; // 30 MiB (safely below 32 MiB limit)

async function uploadFileInChunks(file) {
    const totalChunks = Math.ceil(file.size / CHUNK_SIZE);
    let chunkIndex = 0;
    const uploadUrl = 'https://i2a2agent-459577242298.southamerica-east1.run.app/upload_chunk';
    
    // Generate a unique ID for this upload session
    const uploadId = `${file.name}-${Date.now()}`; 

    fileContentElement.textContent = `\n⚙️ Preparing to upload in ${totalChunks} chunks...\n` + fileContentElement.textContent;
    
    while (chunkIndex < totalChunks) {
        const start = chunkIndex * CHUNK_SIZE;
        const end = Math.min(file.size, start + CHUNK_SIZE);
        const chunk = file.slice(start, end);

        const formData = new FormData();
        formData.append('file_chunk', chunk);
        formData.append('filename', file.name);
        formData.append('upload_id', uploadId);
        formData.append('chunk_index', chunkIndex);
        formData.append('total_chunks', totalChunks);
        formData.append('file_size', file.size); // Pass total size for verification

        let isChunkUploaded = false;
        let retries = 0;
        const MAX_RETRIES = 3;

        while (!isChunkUploaded && retries < MAX_RETRIES) {
            try {
                // Update UI progress
                const progressText = `📤 Uploading Chunk ${chunkIndex + 1}/${totalChunks} (${(end / file.size * 100).toFixed(2)}%)\n`;
                fileContentElement.textContent = progressText + fileContentElement.textContent;
                
                const response = await fetch(uploadUrl, {
                    method: 'POST',
                    body: formData 
                    // No Content-Type needed for FormData
                });

                if (!response.ok) {
                    const errorBody = await response.json().catch(() => ({ message: 'Non-JSON response' }));
                    throw new Error(`Server returned status ${response.status}: ${errorBody.error || 'Chunk upload failed'}`);
                }

                const result = await response.json();
                
                if (result.status === 'completed') {
                    // This is the final response after the last chunk is received
                    return result; 
                }
                
                isChunkUploaded = true; // Chunk successfully sent
                chunkIndex++;
                
            } catch (error) {
                retries++;
                console.error(`Error uploading chunk ${chunkIndex}: ${error.message}. Retrying... (${retries}/${MAX_RETRIES})`);
                if (retries >= MAX_RETRIES) {
                    throw new Error(`Failed to upload chunk ${chunkIndex} after ${MAX_RETRIES} attempts. ${error.message}`);
                }
                await new Promise(resolve => setTimeout(resolve, 2000 * retries)); // Backoff delay
            }
        }
    }

    // Should be unreachable if the final 'completed' status is handled inside the loop.
    throw new Error("Upload loop finished without receiving a completion status.");
}

function toggleStateDropBoxOff() {
    const droparea = document.querySelector('.file_input_zone')
    droparea.classList.add('file_received')
}

function toggleStateReportsOn() {
    const report = document.querySelector('.report')
    const charts = document.querySelector('.charts')
    const state = document.querySelector('.state')
    
    report.classList.add('on')
    charts.classList.add('on')
    state.classList.add('on')
}

async function get_report() {
    const url = $SCRIPT_ROOT + '/get_report'; 
    
    try {
        const response = await fetch(url, {
            method: 'POST',
            // body: JSON.stringify({ message: userMessage }),
            mode: 'cors',
            headers: {
                'Content-Type': 'application/json'
            },
        });

        if (!response.ok) {
            // Handle HTTP errors (e.g., 404, 500)
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.json();
        
        // Use the marked library to convert markdown to HTML
        let htmlContent = marked.parse(data.report);
        
        return htmlContent;

    } catch (error) {
        console.error('API Error:', error);
        // Return a default error message as HTML
        return `<div>There was a problem getting the message: ${error.message}</div>`;
    }
}

function updateReportArea(content) {
    const repotArea = document.querySelector('.report__area');
    repotArea.innerHTML = content;
}

async function get_state() {
    const url = $SCRIPT_ROOT + '/get_state'; 
    
    try {
        const response = await fetch(url, {
            method: 'POST',
            // body: JSON.stringify({ message: userMessage }),
            mode: 'cors',
            headers: {
                'Content-Type': 'application/json'
            },
        });

        if (!response.ok) {
            // Handle HTTP errors (e.g., 404, 500)
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.json();
        
        // Use the marked library to convert markdown to HTML
        let htmlContent = data.state;
        
        return htmlContent;

    } catch (error) {
        console.error('API Error:', error);
        // Return a default error message as HTML
        return `<div>There was a problem getting the state: ${error.message}</div>`;
    }
}

function updateStatetArea(content) {
    const repotArea = document.querySelector('.state__area');
    repotArea.innerHTML = content;

    const htmlContent = content.map(line => 
            `${line}`
        ).join(''); // Join all the paragraph strings together

    repotArea.innerHTML = htmlContent;

}

const gallery = document.getElementById('gallery');
const modal = document.getElementById('modal');
const modalImg = document.getElementById('modal-img');
const modalDescription = document.getElementById('modal-description');

function openModal(src, description) {
    modal.classList.add('active');
    modalImg.src = "https://storage.googleapis.com/meu-jukebox-instances/agente/" + src;
    modalDescription.textContent = description;
}

function closeModal() {
    modal.classList.remove('active');
}

modal.onclick = (e) => {
    if (e.target === modal) {
        closeModal();
    }
};

async function get_charts() {
    const url = $SCRIPT_ROOT + '/get_charts'; 
    
    try {
        const response = await fetch(url, {
            method: 'POST',
            // body: JSON.stringify({ message: userMessage }),
            mode: 'cors',
            headers: {
                'Content-Type': 'application/json'
            },
        });

        if (!response.ok) {
            // Handle HTTP errors (e.g., 404, 500)
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const data = await response.json();
        
        // Use the marked library to convert markdown to HTML
        let file_list = data.charts;
        
        return file_list;

    } catch (error) {
        console.error('API Error:', error);
        // Return a default error message as HTML
        return `<div>There was a problem getting the state: ${error.message}</div>`;
    }
}

function updateCharttArea(images) {
    // 1. Clear existing content 🗑️
    // Assumes 'gallery' is defined and refers to the container element
    // where you are adding the images.
    if (gallery) {
        gallery.innerHTML = ''; 
    }

    // 2. Add the new content
    images.forEach(item => {
        const div = document.createElement('div');
        div.className = 'gallery-item';
        div.innerHTML = `
            <img src="https://storage.googleapis.com/meu-jukebox-instances/agente/${item.file_name}" alt="${item.chart_description}">
            <div class="description">${item.chart_description}</div>
        `;
        div.onclick = () => openModal(item.file_name, item.chart_description);
        
        // Ensure 'gallery' is available before attempting to append
        if (gallery) {
            gallery.appendChild(div);
        }
    });
}

document.addEventListener("click", function(e) {
    // Check if the clicked element has the "caret" class
    if (e.target.classList.contains("caret")) {
        const nested = e.target.parentElement.querySelector(".nested");
        if (nested) {
            nested.classList.toggle("active");
        }
        e.target.classList.toggle("caret-down");
    }
});