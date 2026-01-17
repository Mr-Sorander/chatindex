// 聊天界面交互逻辑

// DOM 元素
const chatMessages = document.getElementById('chatMessages');
const userInput = document.getElementById('userInput');
const sendBtn = document.getElementById('sendBtn');
const typingIndicator = document.getElementById('typingIndicator');

// 发送消息
async function sendMessage() {
    const message = userInput.value.trim();
    if (!message) return;
    
    // 添加用户消息到界面
    addMessageToChat(message, 'user');
    userInput.value = '';
    
    // 显示打字指示器
    showTypingIndicator();
    
    try {
        // 调用聊天 API
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ message: message })
        });
        
        const data = await response.json();
        const botResponse = data.response;
        
        // 隐藏打字指示器
        hideTypingIndicator();
        
        // 添加机器人回复到界面
        addMessageToChat(botResponse, 'bot');
    } catch (error) {
        console.error('Error:', error);
        hideTypingIndicator();
        addMessageToChat('抱歉，出现了错误。请稍后重试。', 'bot');
    }
}

// 添加消息到聊天界面
function addMessageToChat(message, sender) {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${sender}-message`;
    
    const contentDiv = document.createElement('div');
    contentDiv.className = 'message-content';
    contentDiv.textContent = message;
    
    messageDiv.appendChild(contentDiv);
    chatMessages.appendChild(messageDiv);
    
    // 滚动到底部
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

// 显示打字指示器
function showTypingIndicator() {
    typingIndicator.style.display = 'block';
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

// 隐藏打字指示器
function hideTypingIndicator() {
    typingIndicator.style.display = 'none';
}

// 事件监听器
// 发送按钮点击事件
sendBtn.addEventListener('click', sendMessage);

// 回车键发送消息
userInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        sendMessage();
    }
});