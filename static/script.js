// Get the elements
const sendButton = document.getElementById('send-button')
const userInput = document.getElementById('user-input')
const chatMessages = document.getElementById('chat-messages')
const newChatButton = document.getElementById('new-chat-button')
const exportButton = document.getElementById('export-button')
const sidebar = document.getElementById('sidebar')
const sidebarToggle = document.getElementById('sidebar-toggle')


let currentSessionId = sessionId || ''; 
let lastUserMessage = '';
let cachedSessions = [];
let socket = null;
let useWebsocket = false;
const streamStates = {};
const pendingStreamPrompts = {};

// Profile storage keys
const PROFILE_STORAGE_KEY = 'govadvisor_user_profile';

// Profile management functions
function saveProfileToStorage(profile) {
    try {
        localStorage.setItem(PROFILE_STORAGE_KEY, JSON.stringify(profile));
        console.log('Profile saved to localStorage:', profile);
    } catch (error) {
        console.error('Error saving profile to localStorage:', error);
    }
}

function getProfileFromStorage() {
    try {
        const profileJson = localStorage.getItem(PROFILE_STORAGE_KEY);
        if (profileJson) {
            return JSON.parse(profileJson);
        }
    } catch (error) {
        console.error('Error reading profile from localStorage:', error);
    }
    return null;
}

function clearProfileFromStorage() {
    try {
        localStorage.removeItem(PROFILE_STORAGE_KEY);
        console.log('Profile cleared from localStorage');
    } catch (error) {
        console.error('Error clearing profile from localStorage:', error);
    }
}

const QUICK_ACTION_PROMPTS = {
    shorter: 'Rewrite the following response to be shorter and more concise.',
    expand: 'Expand the following response with additional helpful details.',
    formal: 'Rewrite the following response using a more formal and professional tone.'
};

// Auto-resize textarea
function autoResizeTextarea() {
    if (userInput) {
        userInput.style.height = 'auto'
        const scrollHeight = userInput.scrollHeight
        const newHeight = Math.max(48, Math.min(scrollHeight, 120)) // Min 48px, Max 120px
        userInput.style.height = newHeight + 'px'
        
        // Ensure send button height matches when textarea is single line
        if (scrollHeight <= 48 && sendButton) {
            sendButton.style.height = '48px'
        }
    }
}

// Event listeners
sendButton.addEventListener('click', handleSend)
if (exportButton){
    exportButton.addEventListener('click', exportCurrentChat)
}
if (newChatButton){
    newChatButton.addEventListener('click', startNewChat)
}

// Mobile sidebar toggle
if (sidebarToggle) {
    sidebarToggle.addEventListener('click', function() {
        sidebar.classList.toggle('sidebar-open')
        const isOpen = sidebar.classList.contains('sidebar-open')
        sidebarToggle.setAttribute('aria-expanded', isOpen)
    })
}

// Close sidebar when clicking overlay (mobile)
if (sidebar) {
    sidebar.addEventListener('click', function(e) {
        if (e.target === sidebar && window.innerWidth <= 768) {
            sidebar.classList.remove('sidebar-open')
            if (sidebarToggle) {
                sidebarToggle.setAttribute('aria-expanded', 'false')
            }
        }
    })
}

// Auto-resize on input
if (userInput) {
    userInput.addEventListener('input', autoResizeTextarea)
    // Initial resize
    autoResizeTextarea()
}

function handleSend(){
    const message = userInput.value.trim()
    if(message !==''){
        lastUserMessage = message
        const userTimestamp = new Date().toISOString().slice(0, 19).replace('T', ' ')

        addMessage(message,'user', userTimestamp)
        userInput.value = ''
        autoResizeTextarea() // Reset textarea height
        sendMessage(message)
        
        // Disable send button while processing
        if (sendButton) {
            sendButton.disabled = true
            if (userInput) userInput.disabled = true
        }
    }
    else{
        // Visual feedback for empty message
        if (userInput) {
            userInput.style.borderColor = '#e74c3c'
            setTimeout(() => {
                if (userInput) userInput.style.borderColor = '#e8e5d8'
            }, 1000)
        }
    }
}

// Function to map mode names to friendly display names
function getModeDisplayName(mode) {
    const modeMap = {
        'sentiment': 'Sentiment Analysis',
        'policy': 'Policy Analysis',
        'draft': 'Content Drafting',
        'governance_qa': 'Governance Q&A'
    }
    return modeMap[mode] || mode
}

// Function to create mode badge HTML
function createModeBadge(mode, profile, dataSources) {
    if (!mode) return null
    
    const badgeContainer = document.createElement('div')
    badgeContainer.classList.add('mode-badge-container')
    
    // Mode row
    const modeRow = document.createElement('div')
    modeRow.classList.add('mode-badge-row')
    
    const modeLabel = document.createElement('span')
    modeLabel.classList.add('mode-badge-label')
    modeLabel.textContent = 'Mode:'
    
    const modeValue = document.createElement('span')
    modeValue.classList.add('mode-badge-value')
    modeValue.textContent = getModeDisplayName(mode)
    
    modeRow.appendChild(modeLabel)
    modeRow.appendChild(modeValue)
    badgeContainer.appendChild(modeRow)
    
    // Profile row (if profile exists)
    if (profile && profile.role && profile.scope) {
        const profileRow = document.createElement('div')
        profileRow.classList.add('mode-badge-row')
        
        const profileLabel = document.createElement('span')
        profileLabel.classList.add('mode-badge-label')
        profileLabel.textContent = 'Profile:'
        
        const profileValue = document.createElement('span')
        profileValue.classList.add('mode-badge-value')
        profileValue.textContent = `${profile.role} ng ${profile.scope}`
        
        profileRow.appendChild(profileLabel)
        profileRow.appendChild(profileValue)
        badgeContainer.appendChild(profileRow)
    }
    
    // Data Sources row (if data sources exist)
    if (dataSources && dataSources.length > 0) {
        const sourcesRow = document.createElement('div')
        sourcesRow.classList.add('mode-badge-row')
        
        const sourcesLabel = document.createElement('span')
        sourcesLabel.classList.add('mode-badge-label')
        sourcesLabel.textContent = 'Data Sources:'
        
        const sourcesValue = document.createElement('span')
        sourcesValue.classList.add('mode-badge-value')
        
        // Create separate badge items for each data source
        dataSources.forEach((source, index) => {
            const badgeItem = document.createElement('span')
            badgeItem.classList.add('badge-item')
            badgeItem.textContent = source
            sourcesValue.appendChild(badgeItem)
            
            // Add spacing between badges (handled by CSS margin-left)
        })
        
        sourcesRow.appendChild(sourcesLabel)
        sourcesRow.appendChild(sourcesValue)
        badgeContainer.appendChild(sourcesRow)
    }
    
    return badgeContainer
}

// Function to add messages to the chat
function addMessage(message = '', sender, timestamp, options = {}){
    const {
        userPrompt = null,
        messageId = null,
        feedback = null,
        mode = null,
        profile = null,
        dataSources = [],
        webResults = null
    } = options

    // Create message container
    const messageContainer = document.createElement('div')
    messageContainer.classList.add('message-container', sender)
    
    if (sender === 'bot') {
        setupBotMessageUI(messageContainer, message, userPrompt, messageId, feedback, { webResults: webResults })
        
        // Add mode badge if mode is detected
        if (mode) {
            const modeBadge = createModeBadge(mode, profile, dataSources)
            if (modeBadge) {
                messageContainer.insertBefore(modeBadge, messageContainer.firstChild)
            }
        }
    }

    // Create message content
    const messageElement = document.createElement('div')
    messageElement.classList.add('message-content')
    renderMessageContent(messageElement, message, sender)

    // Create timestamp element
    const timestampElement = document.createElement('div')
    timestampElement.classList.add('message-timestamp')
    timestampElement.textContent = format_timestamp(timestamp)

    // Append elements to the container
    messageContainer.appendChild(messageElement)
    messageContainer.appendChild(timestampElement)


    chatMessages.appendChild(messageContainer)
    smoothScrollToBottom()

}

function setupBotMessageUI(container, message, userPrompt, messageId, feedback, options = {}) {
    if (!container) return
    
    // Remove existing action blocks if any (useful when finalizing streamed messages)
    const existingActions = container.querySelectorAll('.message-actions, .bot-inline-actions')
    existingActions.forEach(actionEl => actionEl.remove())
    
    const webResults = options.webResults || null

    const floatingActions = document.createElement('div')
    floatingActions.classList.add('message-actions')

    const regenBtn = document.createElement('button')
    regenBtn.classList.add('message-regenerate')
    regenBtn.setAttribute('aria-label', 'Regenerate response')
    regenBtn.innerHTML = '↻'
    regenBtn.addEventListener('click', () => {
        handleRegenerate(userPrompt || lastUserMessage)
    })

    const copyBtn = document.createElement('button')
    copyBtn.classList.add('message-copy')
    copyBtn.setAttribute('aria-label', 'Copy response')
    copyBtn.textContent = '📋'
    copyBtn.addEventListener('click', () => handleCopy(message, copyBtn))

    floatingActions.appendChild(copyBtn)
    floatingActions.appendChild(regenBtn)
    container.appendChild(floatingActions)

    const inlineActions = document.createElement('div')
    inlineActions.classList.add('bot-inline-actions')

    const quickActionsWrapper = document.createElement('div')
    quickActionsWrapper.classList.add('message-quick-actions')
    quickActionsWrapper.appendChild(createQuickActionButton('Shorter', 'shorter', userPrompt, message))
    quickActionsWrapper.appendChild(createQuickActionButton('Explain more', 'expand', userPrompt, message))
    quickActionsWrapper.appendChild(createQuickActionButton('Formal tone', 'formal', userPrompt, message))
    quickActionsWrapper.appendChild(createRatingButton())
    
    // Add "View Sources" button if web results are available
    if (options && options.webResults && options.webResults.length > 0) {
        const viewSourcesBtn = document.createElement('button')
        viewSourcesBtn.classList.add('quick-action-button', 'view-sources-button')
        viewSourcesBtn.textContent = '📚 Sources'
        viewSourcesBtn.addEventListener('click', () => {
            updateSourcesDrawer(options.webResults)
            toggleSourcesDrawer()
        })
        quickActionsWrapper.appendChild(viewSourcesBtn)
    }

    const feedbackWrapper = document.createElement('div')
    feedbackWrapper.classList.add('message-feedback')
    const upButton = createFeedbackButton('👍', 'up', messageId, feedback === 'up')
    const downButton = createFeedbackButton('👎', 'down', messageId, feedback === 'down')
    feedbackWrapper.appendChild(upButton)
    feedbackWrapper.appendChild(downButton)

    inlineActions.appendChild(quickActionsWrapper)
    inlineActions.appendChild(feedbackWrapper)
    container.appendChild(inlineActions)
}

// Smooth scroll function
function smoothScrollToBottom() {
    chatMessages.scrollTo({
        top: chatMessages.scrollHeight,
        behavior: 'smooth'
    })
}

// Auto-scroll when new messages arrive
const observer = new MutationObserver(function(mutations) {
    smoothScrollToBottom()
})

if (chatMessages) {
    observer.observe(chatMessages, {
        childList: true,
        subtree: true
    })
}

// Function to send messages to the chat
function sendMessage(message){
    showLoadingIndicator()

    // Get profile from localStorage to send with message
    const savedProfile = getProfileFromStorage();

    // Prepare request data
    const requestData = {
        text: message,
        session_id: currentSessionId,
        include_context: true
    };

    // If profile exists in localStorage, send it to backend
    // Backend will use it if no profile exists in session
    if (savedProfile) {
        requestData.profile_from_storage = savedProfile;
    }

    if (socket && socket.connected) {
        sendViaSocket(requestData, message)
    } else {
        sendViaHttp(requestData, message)
    }
}

function sendViaHttp(requestData, originalMessage) {
    axios.post('/chat', requestData)
    .then(response => {
        const botMessage = response.data.response
        hideLoadingIndicator()
        const botTimestamp = response.data.timestamp

        // Re-enable send button
        if (sendButton) sendButton.disabled = false
        if (userInput) userInput.disabled = false

        if (response.data.profile_saved) {
            const profile = {
                role: response.data.profile?.role,
                scope: response.data.profile?.scope,
                level: response.data.profile?.level
            }
            if (profile.role && profile.scope) {
                saveProfileToStorage(profile)
                updateProfileUI()
            }
        } else if (response.data.profile) {
            updateProfileUI()
        }

        addMessage(botMessage,'bot',botTimestamp,{ 
            userPrompt: originalMessage, 
            messageId: response.data.message_id,
            mode: response.data.mode,
            profile: response.data.profile,
            dataSources: response.data.data_sources || [],
            webResults: response.data.web_results || null
        })
        
        // Update sources drawer if web results are available
        if (response.data.web_results && response.data.web_results.length > 0) {
            updateSourcesDrawer(response.data.web_results)
        }
    })
    .catch(error => {
        hideLoadingIndicator()
        if (sendButton) sendButton.disabled = false
        if (userInput) userInput.disabled = false
        
        console.error('Error sending message:',error)
        const errorTimestamp = new Date().toISOString().slice(0, 19).replace('T', ' ')
        addMessage('Sorry, I encountered an error. Please try again.', 'bot', errorTimestamp)
    })
}

function sendViaSocket(requestData, userPrompt) {
    const tempId = requestData.temp_id || `stream-${Date.now()}-${Math.floor(Math.random() * 10000)}`
    requestData.temp_id = tempId
    pendingStreamPrompts[tempId] = userPrompt
    socket.emit('send_message', requestData)
}


// Event listener for enter key (Enter to send, Shift+Enter for new line)
if (userInput) {
    userInput.addEventListener('keydown', function(event) {
        if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault()
            handleSend()
        }
        // Shift+Enter allows new line (default behavior)
    })
}


// Function to show loading indicator
function showLoadingIndicator(){
    // Create container similar to message structure
    const container = document.createElement('div')
    container.classList.add('message-container', 'bot')
    
    const loadingElement = document.createElement('div')
    loadingElement.id = 'loading-indicator'
    loadingElement.textContent = 'GovAdvisor is typing...'
    
    container.appendChild(loadingElement)
    chatMessages.appendChild(container)
    smoothScrollToBottom()
}

function hideLoadingIndicator(){
    const loadingElement = document.getElementById('loading-indicator')
    if(loadingElement){
        // Remove the container (which includes the loading indicator)
        const container = loadingElement.closest('.message-container')
        if(container){
            container.remove()
        } else {
            loadingElement.remove()
        }
    }
}

function initializeSocket(){
    if (typeof io === 'undefined') {
        console.warn('Socket.io not available. Falling back to HTTP.')
        return
    }

    socket = io()

    socket.on('connect', () => {
        useWebsocket = true
    })

    socket.on('disconnect', () => {
        useWebsocket = false
    })

    socket.on('stream_start', handleStreamStart)
    socket.on('stream_chunk', handleStreamChunk)
    socket.on('stream_complete', handleStreamComplete)
    socket.on('stream_final', handleStreamFinal)
    socket.on('stream_error', handleStreamError)
}

function ensureStreamingState(tempId){
    if (streamStates[tempId]) {
        return streamStates[tempId]
    }

    const container = document.createElement('div')
    container.classList.add('message-container', 'bot', 'streaming')

    const messageElement = document.createElement('div')
    messageElement.classList.add('message-content')
    container.appendChild(messageElement)

    const timestampElement = document.createElement('div')
    timestampElement.classList.add('message-timestamp')
    timestampElement.textContent = '...'
    container.appendChild(timestampElement)

    chatMessages.appendChild(container)
    smoothScrollToBottom()

    const state = {
        container,
        messageElement,
        timestampElement,
        buffer: '',
        userPrompt: pendingStreamPrompts[tempId] || lastUserMessage
    }

    streamStates[tempId] = state
    return state
}

function handleStreamStart(data = {}){
    hideLoadingIndicator()
    const tempId = data.temp_id || `stream-${Date.now()}`
    ensureStreamingState(tempId)
}

function handleStreamChunk(data = {}){
    const tempId = data.temp_id
    if (!tempId) return
    const chunk = data.text || ''
    const state = ensureStreamingState(tempId)
    state.buffer += chunk
    state.messageElement.textContent = state.buffer
    smoothScrollToBottom()
}

function handleStreamComplete(data = {}){
    const tempId = data.temp_id
    if (!tempId || !streamStates[tempId]) return
    const state = streamStates[tempId]
    if (data.full_text) {
        state.buffer = data.full_text
        state.messageElement.textContent = state.buffer
    }
}

function handleStreamFinal(data = {}){
    hideLoadingIndicator()
    const tempId = data.temp_id
    const state = tempId ? streamStates[tempId] : null
    const promptForActions = pendingStreamPrompts[tempId] || lastUserMessage
    const finalText = data.response || data.full_text || (state ? state.buffer : '')
    const timestampValue = data.timestamp || new Date().toISOString().slice(0, 19).replace('T', ' ')

    if (state) {
        state.buffer = finalText
        renderMessageContent(state.messageElement, finalText, 'bot')
        state.timestampElement.textContent = format_timestamp(timestampValue)
        
        // Add mode badge if mode is detected
        if (data.mode) {
            const modeBadge = createModeBadge(data.mode, data.profile, data.data_sources || [])
            if (modeBadge) {
                state.container.insertBefore(modeBadge, state.messageElement)
            }
        }
        
        setupBotMessageUI(
            state.container,
            finalText,
            state.userPrompt || promptForActions,
            data.message_id,
            null
        )
        state.container.classList.remove('streaming')
        delete streamStates[tempId]
    } else if (finalText) {
        addMessage(finalText, 'bot', timestampValue, { 
            userPrompt: promptForActions, 
            messageId: data.message_id,
            mode: data.mode,
            profile: data.profile,
            dataSources: data.data_sources || [],
            webResults: data.web_results || null
        })
        
        // Update sources drawer if web results are available
        if (data.web_results && data.web_results.length > 0) {
            updateSourcesDrawer(data.web_results)
        }
    }

    if (sendButton) sendButton.disabled = false
    if (userInput) userInput.disabled = false

    if (data.profile_saved) {
        const profile = {
            role: data.profile?.role,
            scope: data.profile?.scope,
            level: data.profile?.level
        }
        if (profile.role && profile.scope) {
            saveProfileToStorage(profile)
            updateProfileUI()
        }
    } else if (data.profile) {
        updateProfileUI()
    }

    if (tempId) {
        delete pendingStreamPrompts[tempId]
    }
}

function handleStreamError(data = {}){
    hideLoadingIndicator()
    if (sendButton) sendButton.disabled = false
    if (userInput) userInput.disabled = false

    const tempId = data.temp_id
    if (tempId && streamStates[tempId]) {
        streamStates[tempId].container.remove()
        delete streamStates[tempId]
    }
    if (tempId) {
        delete pendingStreamPrompts[tempId]
    }

    const errorTimestamp = new Date().toISOString().slice(0, 19).replace('T', ' ')
    const errorMsg = data.error || 'Sorry, I encountered an error. Please try again.'
    addMessage(errorMsg, 'bot', errorTimestamp)
}

function loadChatHistory(){
    if(chatHistory && chatHistory.length > 0){
        chatHistory.forEach(function(conversation){

            const userMessage = conversation[1]
            const botMessage = conversation[2]
            const timestamp = conversation[3]
            const messageId = conversation[0]
            const feedback = conversation[5]
            // New format: mode, data_sources, and web_results are at indices 6, 7, and 8
            const mode = conversation[6] || null
            const dataSources = conversation[7] || []
            const webResults = conversation[8] || null
            // Profile is at index 9 if available
            const profile = conversation[9] || null

            addMessage(userMessage,'user',timestamp)
            lastUserMessage = userMessage
            // Include mode, profile, data_sources, and web_results for badges and sources in chat history
            addMessage(botMessage,'bot',timestamp,{ 
                userPrompt: userMessage, 
                messageId: messageId, 
                feedback: feedback,
                mode: mode,
                profile: profile,
                dataSources: dataSources,
                webResults: webResults
            })
        })
    }
    else{
        showWelcomeMessage()
    }
}


function showWelcomeMessage(){
    const welcomeText = "Hello! I'm GovAdvisor, your AI assistant. How can I help you today?"
    const currentTimestamp = new Date().toISOString().slice(0, 19).replace('T', ' ')

    const welcomeContainer = document.createElement('div')
    welcomeContainer.classList.add('welcome-message-container')

    //set the text to welcome text
    const welcomeContent = document.createElement('div')
    welcomeContent.classList.add('welcome-message-content')
    welcomeContent.textContent = welcomeText

    //create timestamp element
    const timestampElement = document.createElement('div')
    timestampElement.classList.add('message-timestamp')
    timestampElement.textContent = format_timestamp(currentTimestamp)

    //append elements to the container
    welcomeContainer.appendChild(welcomeContent)
    welcomeContainer.appendChild(timestampElement)
    
    // Append container to chatMessages
    chatMessages.appendChild(welcomeContainer)
    // Smooth scroll to show welcome message
    setTimeout(() => {
        smoothScrollToBottom()
    }, 100)
}

function handleRegenerate(prompt){
    const promptToUse = prompt || lastUserMessage
    if(!promptToUse){
        alert('No previous message to regenerate')
        return
    }

    showLoadingIndicator()
    axios.post('/chat/regenerate',{
        text:promptToUse,
        session_id:currentSessionId,
        include_context:false
    })
    .then(response => {
        hideLoadingIndicator()
        const botMessage = response.data.response
        const botTimestamp = response.data.timestamp
        addMessage(botMessage,'bot',botTimestamp,{ 
            userPrompt: promptToUse, 
            messageId: response.data.message_id,
            mode: response.data.mode,
            profile: response.data.profile,
            dataSources: response.data.data_sources || []
        })
    })
    .catch(error => {
        hideLoadingIndicator()
        console.error('Error regenerating message:',error)
        alert('Failed to regenerate message. Please try again.')
    })
}

function createQuickActionButton(label, actionType, userPrompt, botMessage){
    const button = document.createElement('button')
    button.classList.add('quick-action-button')
    button.textContent = label
    button.addEventListener('click', () => handleQuickAction(actionType, userPrompt, botMessage))
    return button
}

function createRatingButton(){
    const button = document.createElement('button')
    button.classList.add('quick-action-button', 'rating-button')
    button.textContent = '📊 Rating'
    button.addEventListener('click', handleRatingFetch)
    return button
}

function handleRatingFetch(){
    showLoadingIndicator()
    
    axios.post('/chat/rating', {
        session_id: currentSessionId
    })
    .then(response => {
        hideLoadingIndicator()
        if (response.data.success) {
            const ratingMessage = response.data.response
            const botTimestamp = response.data.timestamp
            addMessage(ratingMessage, 'bot', botTimestamp, { 
                messageId: response.data.message_id,
                mode: response.data.mode || null,
                profile: response.data.profile || null,
                dataSources: response.data.data_sources || []
            })
        } else {
            alert(response.data.message || 'Unable to fetch rating. Please make sure your profile is set.')
        }
    })
    .catch(error => {
        hideLoadingIndicator()
        console.error('Error fetching rating:', error)
        if (error.response && error.response.data && error.response.data.error) {
            alert(error.response.data.error)
        } else {
            alert('Failed to fetch rating. Please try again.')
        }
    })
}

function handleQuickAction(actionType, userPrompt, botMessage){
    const modifier = QUICK_ACTION_PROMPTS[actionType]
    if(!modifier || !botMessage){
        alert('Action unavailable right now.')
        return
    }
    const promptContext = userPrompt || lastUserMessage || ''
    showLoadingIndicator()
    const composedPrompt = `${modifier}\n\nOriginal question: ${promptContext}\n\nOriginal response:\n${botMessage}`

    axios.post('/chat/regenerate',{
        text: composedPrompt,
        session_id: currentSessionId,
        include_context: false
    })
    .then(response => {
        hideLoadingIndicator()
        const newBotMessage = response.data.response
        const botTimestamp = response.data.timestamp
        addMessage(newBotMessage,'bot',botTimestamp,{ 
            userPrompt: promptContext, 
            messageId: response.data.message_id,
            mode: response.data.mode,
            profile: response.data.profile,
            dataSources: response.data.data_sources || []
        })
    })
    .catch(error => {
        hideLoadingIndicator()
        console.error('Error applying quick action:',error)
        alert('Failed to apply quick action. Please try again.')
    })
}

function handleCopy(text, button){
    if(!text){
        return
    }
    if(navigator.clipboard){
        navigator.clipboard.writeText(text)
        .then(() => showCopyConfirmation(button))
        .catch(() => fallbackCopy(text, button))
    } else {
        fallbackCopy(text, button)
    }
}

function fallbackCopy(text, button){
    const textarea = document.createElement('textarea')
    textarea.value = text
    document.body.appendChild(textarea)
    textarea.select()
    document.execCommand('copy')
    document.body.removeChild(textarea)
    showCopyConfirmation(button)
}

function showCopyConfirmation(button){
    if(!button){
        return
    }
    const original = button.textContent
    button.textContent = '✔'
    setTimeout(() => {
        button.textContent = '📋'
    },1000)
}

function createFeedbackButton(label, value, messageId, isActive){
    const button = document.createElement('button')
    button.classList.add('feedback-button')
    button.dataset.feedbackValue = value
    if(isActive){
        button.classList.add('active')
    }
    button.textContent = label
    button.addEventListener('click', () => handleFeedback(messageId, value, button))
    return button
}

function handleFeedback(messageId, value, button){
    if(!messageId){
        alert('Please wait for this response to save before leaving feedback.')
        return
    }
    const alreadyActive = button.classList.contains('active')
    const newValue = alreadyActive ? null : value

    axios.post('/feedback',{
        message_id: messageId,
        feedback: newValue
    })
    .then(() => {
        const siblings = button.parentElement.querySelectorAll('.feedback-button')
        siblings.forEach(sib => {
            sib.classList.toggle('active', newValue && sib.dataset.feedbackValue === newValue)
        })
    })
    .catch(error => {
        console.error('Error saving feedback:', error)
        alert('Failed to submit feedback. Please try again.')
    })
}


document.addEventListener('DOMContentLoaded',function(){
    loadChatHistory()
    loadChatSessions()
    initializeProfileUI()
    initializeSocket()
    
    // Initialize sources drawer toggle
    const sourcesToggle = document.getElementById('sources-drawer-toggle')
    if (sourcesToggle) {
        sourcesToggle.addEventListener('click', toggleSourcesDrawer)
    }
    
    // Initialize GovAdvisor Dashboard toggle
    const dashboardToggle = document.getElementById('dashboard-toggle')
    const dashboard = document.getElementById('govadvisor-dashboard')
    if (dashboardToggle && dashboard) {
        dashboardToggle.addEventListener('click', function() {
            dashboard.classList.toggle('collapsed')
            const toggleIcon = dashboardToggle.querySelector('.toggle-icon')
            if (toggleIcon) {
                const isCollapsed = dashboard.classList.contains('collapsed')
                toggleIcon.textContent = isCollapsed ? '▶' : '▼'
            }
        })
    }
    
    // Setup clear profile button
    const clearProfileButton = document.getElementById('clear-profile-button');
    if (clearProfileButton) {
        clearProfileButton.addEventListener('click', function() {
            if (confirm('Are you sure you want to clear your profile? You will need to introduce yourself again.')) {
                clearProfileFromStorage();
                updateProfileUI();
                // Reload page to clear any cached profile
                window.location.reload();
            }
        });
    }
    
    // Close sidebar when clicking outside on mobile
    document.addEventListener('click', function(e) {
        if (window.innerWidth <= 768 && sidebar && sidebarToggle) {
            const isClickInsideSidebar = sidebar.contains(e.target)
            const isClickOnToggle = sidebarToggle.contains(e.target)
            
            if (!isClickInsideSidebar && !isClickOnToggle && sidebar.classList.contains('sidebar-open')) {
                sidebar.classList.remove('sidebar-open')
                sidebarToggle.setAttribute('aria-expanded', 'false')
            }
        }
    })
    
    // Handle window resize
    window.addEventListener('resize', function() {
        if (window.innerWidth > 768 && sidebar) {
            sidebar.classList.remove('sidebar-open')
            if (sidebarToggle) {
                sidebarToggle.setAttribute('aria-expanded', 'true')
            }
        }
    })
})

// Initialize and display profile UI
function initializeProfileUI() {
    updateProfileUI();
}

function updateProfileUI() {
    const profileInfo = document.getElementById('profile-info');
    const profileText = document.getElementById('profile-text');
    const clearProfileButton = document.getElementById('clear-profile-button');
    
    const savedProfile = getProfileFromStorage();
    
    if (savedProfile && savedProfile.role && savedProfile.scope) {
        // Show profile info
        if (profileInfo) profileInfo.style.display = 'block';
        if (profileText) {
            profileText.textContent = `${savedProfile.role} of ${savedProfile.scope}`;
        }
        if (clearProfileButton) clearProfileButton.style.display = 'block';
    } else {
        // Hide profile info
        if (profileInfo) profileInfo.style.display = 'none';
        if (clearProfileButton) clearProfileButton.style.display = 'none';
    }
}


function startNewChat(){
    // Redirect to home page without session_id to create a new chat
    window.location.href = '/'
}



function displayChatHistoryButtons(sessions){
    const chatSessions = document.getElementById('chat-sessions')
    chatSessions.innerHTML = ''
    
    sessions.forEach(function(sessionId){
        if(!sessionId || !sessionId.session_id || sessionId.session_id=== null){
            return
        }
        // Create container for button and delete button
        const container = document.createElement('div')
        container.classList.add('chat-history-item')
        container.style.display = 'flex'
        container.style.alignItems = 'center'
        container.style.gap = '5px'

        const button = document.createElement('button')
        button.classList.add('chat-history-button')
        button.textContent = sessionId.title || 'New Chat'
        button.style.flex = '1'  // Take remaining space


        button.addEventListener('click',function(){
            window.location.href = '/?session_id=' + sessionId.session_id
        })
       
        if (sessionId.session_id === currentSessionId){
            button.classList.add('active')
        }

        // Create delete button
        const deleteButton = document.createElement('button')
        deleteButton.textContent = '🗑️'  // Or 'X' or 'Delete'
        deleteButton.classList.add('delete-session-button')
        deleteButton.addEventListener('click', function(e){
            e.stopPropagation()  // Prevent triggering the main button click
            deleteSession(sessionId.session_id)
        })

        container.appendChild(button)
        container.appendChild(deleteButton)
        chatSessions.appendChild(container)
        
        const editButton = document.createElement('button')
        editButton.textContent = '✏️'
        editButton.classList.add('edit-title-button')

        editButton.addEventListener('click',function(e){
            e.stopPropagation()
            editSessionTitle(button, sessionId.session_id, sessionId.title || 'New Chat')
        })
        container.appendChild(editButton)
    })
 

}

function editSessionTitle(buttonElement, sessionId, currentTitle) {
    const container = buttonElement.parentElement
    const input = document.createElement('input')
    input.value = currentTitle || ''
    input.classList.add('edit-title-input')

    const finishEdit = () => {
        const newTitle = input.value.trim() || 'New Chat'
        saveSessionTitle(sessionId, newTitle)
            .then(() => {
                buttonElement.textContent = newTitle
                container.replaceChild(buttonElement, input)
            })
            .catch(() => {
                container.replaceChild(buttonElement, input)
            })
    }

    input.addEventListener('blur', finishEdit)
    input.addEventListener('keypress', e => {
        if (e.key === 'Enter') input.blur()
    })

    container.replaceChild(input, buttonElement)
    input.focus()
}


function saveSessionTitle(sessionId, newTitle){
    return axios.put('/sessions/' + sessionId, { title: newTitle })
        .then(() => loadChatSessions())
}

function loadChatSessions(){
    axios.get('/sessions')
    .then(response => {
        cachedSessions = response.data.sessions || []
        renderSessionList()

    })
    .catch(error => {
        console.error('Error loading chat sessions:',error)
    })
}

function renderSessionList(){
    displayChatHistoryButtons(cachedSessions)
}


function deleteSession(sessionId){

    if(confirm('Are you sure you want to delete this chat session?')){
        axios.delete('/sessions/' + sessionId)
        .then(response => {
            loadChatSessions()
            if(sessionId === currentSessionId){
                window.location.href = '/'
            }
        })
        .catch(error => {
            console.error('Error deleting session:',error)
            alert('Failed to delete session. Please try again.')
        })
    }
}


function format_timestamp(timestampString){
    if(!timestampString) return ''

    const now = new Date()
    const MessageDate = new Date(timestampString)
    const diffSeconds = Math.floor((now - MessageDate) / 1000)

    // If less than 1 minute ago
    if(diffSeconds < 60){
        return 'Just now'
    }

    // If less than 1 hour ago
    if(diffSeconds < 3600){
        const minutes = Math.floor(diffSeconds / 60)
        return minutes + (minutes === 1 ? ' minute ago' : ' minutes ago')
    }

    // If less than 24 hours ago
    if(diffSeconds < 86400){
        const hours = Math.floor(diffSeconds / 3600)
        return hours + (hours === 1 ? ' hour ago' : ' hours ago')
    }

    // If today
    if(now.toDateString() === MessageDate.toDateString()){
        return 'Today at ' + MessageDate.toLocaleTimeString('en-US', { 
            hour: 'numeric', 
            minute: '2-digit',
            hour12: true 
        })
    }

    // If yesterday
    const yesterday = new Date(now)
    yesterday.setDate(yesterday.getDate() - 1)
    if(yesterday.toDateString() === MessageDate.toDateString()){
        return 'Yesterday at ' + MessageDate.toLocaleTimeString('en-US', { 
            hour: 'numeric', 
            minute: '2-digit',
            hour12: true 
        })
    }

    // If this week
    const daysDiff = Math.floor((now - MessageDate) / (1000 * 60 * 60 * 24))
    if(daysDiff < 7){
        const dayNames = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
        return dayNames[MessageDate.getDay()] + ' at ' + MessageDate.toLocaleTimeString('en-US', { 
            hour: 'numeric', 
            minute: '2-digit',
            hour12: true 
        })
    }

    // Otherwise, show date and time
    const showYear = now.getFullYear() !== MessageDate.getFullYear()
    return MessageDate.toLocaleDateString('en-US', { 
        month: 'short', 
        day: 'numeric',
        year: showYear ? 'numeric' : undefined
    }) + ' at ' + MessageDate.toLocaleTimeString('en-US', { 
        hour: 'numeric', 
        minute: '2-digit',
        hour12: true 
    })

}

function renderMessageContent(element, message, sender){
    const content = message || ''
    if(sender === 'bot' && window.marked){
        element.innerHTML = marked.parse(content)
    }else{
        element.textContent = content
    }
}

function exportCurrentChat(){
    if(!currentSessionId){
        alert('No active chat to export.')
        return
    }
    window.open(`/export/${currentSessionId}`, '_blank')
}

// Source References Drawer Functions
function updateSourcesDrawer(webResults) {
    const sourcesContent = document.getElementById('sources-content')
    const sourcesDrawer = document.getElementById('sources-drawer')
    
    if (!sourcesContent || !sourcesDrawer) return
    
    if (!webResults || webResults.length === 0) {
        sourcesContent.innerHTML = '<p class="sources-empty">No sources available for this response.</p>'
        sourcesDrawer.classList.remove('has-sources')
        return
    }
    
    // Clear existing content
    sourcesContent.innerHTML = ''
    
    // Create sources list
    webResults.forEach((result, index) => {
        const sourceItem = document.createElement('div')
        sourceItem.classList.add('source-item')
        
        const sourceNumber = document.createElement('div')
        sourceNumber.classList.add('source-number')
        sourceNumber.textContent = index + 1
        
        const sourceContent = document.createElement('div')
        sourceContent.classList.add('source-content')
        
        // Title with link
        const title = document.createElement('h4')
        title.classList.add('source-title')
        if (result.link) {
            const titleLink = document.createElement('a')
            titleLink.href = result.link
            titleLink.target = '_blank'
            titleLink.rel = 'noopener noreferrer'
            titleLink.textContent = result.title || 'No title'
            title.appendChild(titleLink)
        } else {
            title.textContent = result.title || 'No title'
        }
        
        // Source and date
        const sourceMeta = document.createElement('div')
        sourceMeta.classList.add('source-meta')
        if (result.source) {
            const sourceName = document.createElement('span')
            sourceName.classList.add('source-name')
            sourceName.textContent = result.source
            sourceMeta.appendChild(sourceName)
        }
        if (result.date) {
            const sourceDate = document.createElement('span')
            sourceDate.classList.add('source-date')
            sourceDate.textContent = result.date
            sourceMeta.appendChild(sourceDate)
        }
        
        // Snippet
        if (result.snippet) {
            const snippet = document.createElement('p')
            snippet.classList.add('source-snippet')
            snippet.textContent = result.snippet
            sourceContent.appendChild(snippet)
        }
        
        sourceContent.appendChild(title)
        if (sourceMeta.children.length > 0) {
            sourceContent.appendChild(sourceMeta)
        }
        
        sourceItem.appendChild(sourceNumber)
        sourceItem.appendChild(sourceContent)
        sourcesContent.appendChild(sourceItem)
    })
    
    // Show drawer and mark as having sources
    sourcesDrawer.classList.add('has-sources')
}

function toggleSourcesDrawer() {
    const sourcesDrawer = document.getElementById('sources-drawer')
    if (sourcesDrawer) {
        sourcesDrawer.classList.toggle('drawer-open')
    }
}
