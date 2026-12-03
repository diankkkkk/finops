let conversationId = null;

document.getElementById("genie-form").addEventListener("submit", async function (e) {
    e.preventDefault();

    const queryInput = document.getElementById("user-query");
    const query = queryInput.value.trim(); // Get user input
    const conversationHistory = document.getElementById("conversation-history");
    const loadingBar = document.getElementById("loading-bar");
    const urlParams = new URLSearchParams(window.location.search);
    const app = urlParams.get('app');  // Get app from URL

    if (!query) return; // Prevent empty submissions

    // Add user message to conversation history
    const userMessage = document.createElement("div");
    userMessage.className = "chat-bubble user";
    userMessage.textContent = query;
    conversationHistory.appendChild(userMessage);

    // Clear input field and show loading bar
    queryInput.value = "";
    loadingBar.style.display = "block"; // Show loading bar

    try {
        // Determine which endpoint to use based on conversation state
        let endpoint, requestBody;
        
        if (conversationId) {
            // Continue existing conversation
            console.log('Continuing conversation with ID:', conversationId);
            endpoint = "/api/genie/continue_conversation";
            requestBody = {
                question: query,
                app: app,
                conversation_id: conversationId
            };
        } else {
            // Start new conversation
            console.log('Starting new conversation');
            endpoint = "/api/genie/start_conversation";
            requestBody = {
                question: query,
                app: app
            };
        }
        
        console.log('Sending request with:', requestBody);
        const response = await fetch(endpoint, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(requestBody),
        });

        if (!response.ok) {
            console.error('Response not OK:', response.status, response.statusText);
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        console.log('Response status:', response.status);
        const data = await response.json();
        console.log('Response data:', data);

        // Store conversation state for future messages
        if (data.conversation_id && data.message_id) {
            conversationId = data.conversation_id;
            console.log('Stored conversation state:', { conversationId });
        }

        // Add AI response to conversation history
        const botMessage = document.createElement("div");
        botMessage.className = "chat-bubble bot";

        if (data.error) {
            console.error('Error in response:', data.error);
            botMessage.textContent = data.error;
        } else {
            // Check if the response is JSON data that should be displayed as a table
            const responseContent = data.content || data;
            
            // First, try to parse as JSON for table display
            try {
                const jsonData = JSON.parse(responseContent);
                if (Array.isArray(jsonData) && jsonData.length > 0 && typeof jsonData[0] === 'object') {
                    // Create table for JSON data
                    const table = createTableFromJSON(jsonData);
                    botMessage.appendChild(table);
                } else {
                    // Single JSON object or other JSON - display as formatted text
                    console.log('Json data:', jsonData);
                    const formattedText = formatTextResponse(JSON.stringify(jsonData, null, 2));
                    botMessage.innerHTML = formattedText;
                }
            } catch (e) {
                // Not JSON, display as regular formatted text
                const formattedText = formatTextResponse(responseContent);
                botMessage.innerHTML = formattedText;
            }
        }

        conversationHistory.appendChild(botMessage);
    } catch (error) {
        console.error("Error communicating with Genie:", error);
        console.error("Error details:", error.message);

        // Add error message to conversation history
        const errorMessage = document.createElement("div");
        errorMessage.className = "chat-bubble bot";
        errorMessage.textContent = "Error: " + error.message;
        conversationHistory.appendChild(errorMessage);
    } finally {
        // Hide loading bar and scroll to the bottom of the chat section
        loadingBar.style.display = "none"; // Hide loading bar
        conversationHistory.scrollTop = conversationHistory.scrollHeight;
    }
});

// Function to create a table from JSON data
function createTableFromJSON(jsonData) {
    // Check if we need to limit display
    const maxRows = 10;
    const hasMoreData = jsonData.length > maxRows;
    
    // Create container for the table
    const tableContainer = document.createElement('div');
    tableContainer.style.maxHeight = '400px';
    tableContainer.style.overflowY = 'auto';
    tableContainer.style.border = '1px solid #dee2e6';
    tableContainer.style.borderRadius = '6px';
    
    const table = document.createElement('table');
    table.className = 'table table-striped table-bordered table-sm mb-0';
    table.style.width = '100%';
    table.style.fontSize = '14px';
    table.style.marginBottom = '0';
    
    // Create table header
    const thead = document.createElement('thead');
    const headerRow = document.createElement('tr');
    
    // Get column headers from the first object
    const headers = Object.keys(jsonData[0]);
    headers.forEach(header => {
        const th = document.createElement('th');
        th.textContent = header.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
        th.style.backgroundColor = '#4a8abd';
        th.style.color = 'white';
        th.style.padding = '8px';
        th.style.position = 'sticky';
        th.style.top = '0';
        th.style.zIndex = '1';
        headerRow.appendChild(th);
    });
    
    thead.appendChild(headerRow);
    table.appendChild(thead);
    
    // Create table body with ALL rows
    const tbody = document.createElement('tbody');
    jsonData.forEach(row => {
        const tr = document.createElement('tr');
        headers.forEach(header => {
            const td = document.createElement('td');
            let value = row[header];
            
            // Format numbers with commas if they look like currency/numbers
            if (typeof value === 'string' && /^\d+\.?\d*$/.test(value)) {
                const num = parseFloat(value);
                if (!isNaN(num)) {
                    value = num.toLocaleString();
                }
            }
            
            td.textContent = value;
            td.style.padding = '6px 8px';
            tr.appendChild(td);
        });
        tbody.appendChild(tr);
    });
    
    table.appendChild(tbody);
    tableContainer.appendChild(table);
    
    // Add summary text if there's more data
    if (hasMoreData) {
        const summaryDiv = document.createElement('div');
        summaryDiv.style.padding = '8px 12px';
        summaryDiv.style.backgroundColor = '#f8f9fa';
        summaryDiv.style.borderTop = '1px solid #dee2e6';
        summaryDiv.style.fontSize = '12px';
        summaryDiv.style.color = '#6c757d';
        summaryDiv.textContent = `Showing top ${maxRows} of ${jsonData.length} results. Scroll to see more.`;
        tableContainer.appendChild(summaryDiv);
    }
    
    // Add some styling
    tableContainer.style.marginTop = '10px';
    tableContainer.style.marginBottom = '10px';
    
    return tableContainer;
}

// Helper to format text responses with line breaks and lists
function formatTextResponse(text) {
    if (!text) return '';
    // Convert numbered lists to HTML lists
    // 1. ... 2. ... 3. ...
    let formatted = text;
    // Convert double newlines to <br><br>
    formatted = formatted.replace(/\n\n/g, '<br><br>');
    // Convert single newlines to <br>
    formatted = formatted.replace(/\n/g, '<br>');
    // Optionally, convert numbered lists to <ol><li>...</li></ol>
    // This regex finds lines starting with 1. 2. 3. etc.
    if (/\d+\. /.test(formatted)) {
        // Split into lines
        const lines = formatted.split(/<br>|\n/);
        let inList = false;
        let result = '';
        lines.forEach(line => {
            const match = line.match(/^\s*(\d+)\. (.*)$/);
            if (match) {
                if (!inList) {
                    result += '<ol style="margin-left: 1.2em;">';
                    inList = true;
                }
                result += `<li>${match[2]}</li>`;
            } else {
                if (inList) {
                    result += '</ol>';
                    inList = false;
                }
                result += line + '<br>';
            }
        });
        if (inList) result += '</ol>';
        formatted = result;
    }
    return formatted;
}

// SONIA --- Helper to put sample questions into ask a question text box 
function handleSampleQuery(question) {
    // Set the question in the textbox
    document.getElementById('user-query').value = question;
    
    // Trigger form submission
    const form = document.getElementById('genie-form');
    const submitEvent = new Event('submit', { bubbles: true });
    form.dispatchEvent(submitEvent);
}

// Add event listener for new conversation button
document.getElementById("new-conversation-btn").addEventListener("click", function() {
    // Reset conversation state
    conversationId = null;
    
    // Clear conversation history
    const conversationHistory = document.getElementById("conversation-history");
    conversationHistory.innerHTML = "";
    
    console.log("Started new conversation - cleared conversation state");
});