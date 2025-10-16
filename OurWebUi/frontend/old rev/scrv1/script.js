async function loadModels() {
  const res = await fetch("http://127.0.0.1:8082/v1/models");
  const data = await res.json();
  const select = document.getElementById("modelList");
  data.list.forEach(m => {
    const opt = document.createElement("option");
    opt.value = m.id;
    opt.textContent = m.id.split("\\").pop();
    select.appendChild(opt);
  });
}

async function sendMessage() {
  const input = document.getElementById("userInput");
  const log = document.getElementById("chatLog");
  const content = input.value.trim();
  if (!content) return;
  log.innerHTML += `<div class='user'>You: ${content}</div>`;
  input.value = "";

  const body = {
    messages: [{ role: "user", content }],
    params: { temperature: 0.7, top_p: 0.9, max_tokens: 64 }
  };

  const response = await fetch("/api/chat/sse", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  log.innerHTML += `<div class='ai'>AI: <span id='stream'></span></div>`;
  const stream = document.getElementById("stream");

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    stream.textContent += decoder.decode(value, { stream: true });
  }
}

document.getElementById("sendBtn").addEventListener("click", sendMessage);
window.onload = loadModels;
