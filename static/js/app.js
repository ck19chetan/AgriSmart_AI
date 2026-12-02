function speakText(text, lang) {
  if (!("speechSynthesis" in window)) { alert("Text-to-speech is not supported in this browser."); return; }
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = lang === "kn" ? "kn-IN" : "en-IN";
  window.speechSynthesis.speak(utterance);
}
function startVoice(inputId, lang) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { alert("Speech recognition is not available. Try a recent Chrome or Edge browser."); return; }
  const recognition = new SR();
  recognition.lang = lang === "kn" ? "kn-IN" : "en-IN";
  recognition.onresult = e => { document.getElementById(inputId).value = e.results[0][0].transcript; };
  recognition.onerror = () => alert("Microphone recognition failed. Check browser permission or type your question.");
  recognition.start();
}
