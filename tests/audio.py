from interfaces.voice import decode, speak

wav = speak("Проверка связи. Сегодня хорошая погода.")
text = decode(wav)
assert "погода" in text.lower(), text
print(len(wav), text)
