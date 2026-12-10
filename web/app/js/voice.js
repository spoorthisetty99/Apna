// Mic button: records while toggled on, sends the audio to Whisper on the server, then calls onText.
function attachMic(button, onText, getLang) {  // getLang(): 'hinglish' | 'english' | 'hindi'
  if (!navigator.mediaDevices || !window.MediaRecorder) { button.hidden = true; return; }
  let recorder = null;
  const label = button.textContent;

  button.onclick = async () => {
    if (recorder) { recorder.stop(); return; }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({audio: true}); }
    catch (e) { alert('Microphone not available: ' + e.message); return; }
    const chunks = [];
    recorder = new MediaRecorder(stream);
    recorder.ondataavailable = (e) => chunks.push(e.data);
    recorder.onstop = async () => {
      stream.getTracks().forEach(t => t.stop());
      recorder = null;
      button.classList.remove('recording');
      button.textContent = 'Sun raha hoon…';
      button.disabled = true;
      try {
        const form = new FormData();
        form.append('audio', new Blob(chunks, {type: chunks[0]?.type || 'audio/webm'}), 'speech.webm');
        form.append('lang', (getLang && getLang()) || 'hinglish');
        const r = await fetch('/api/transcribe', {method: 'POST', body: form});
        const d = await r.json();
        if (!r.ok) throw new Error(d.detail || r.statusText);
        if (d.text) onText(d.text);
      } catch (e) {
        alert('Could not transcribe: ' + e.message);
      } finally {
        button.textContent = label;
        button.disabled = false;
      }
    };
    recorder.start();
    button.classList.add('recording');
    button.textContent = 'Stop';
  };
}
