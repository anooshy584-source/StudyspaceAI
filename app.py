import os
import re
import io
import math
import tempfile
import subprocess
import textwrap

import streamlit as st
import requests
from bs4 import BeautifulSoup
from google import genai
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from docx import Document
from pptx import Presentation
from mutagen.mp3 import MP3
import imageio_ffmpeg
from youtube_transcript_api import YouTubeTranscriptApi


# ================= PAGE CONFIG =================

st.set_page_config(
    page_title="StudySpace AI",
    page_icon="📚",
    layout="wide"
)

st.title("📚 StudySpace AI")
st.write("Your personal AI-powered study companion.")


# ================= SESSION STATE =================

defaults = {
    "source_text": "",
    "source_name": "",
    "summary": "",
    "quiz": "",
    "flashcards": "",
    "audio_script": "",
    "audio_file": None,
    "video_file": None
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ================= SETTINGS =================

st.sidebar.header("⚙️ Settings")

api_key = st.sidebar.text_input(
    "Gemini API Key",
    type="password"
)

if not api_key:
    api_key = os.getenv("GEMINI_API_KEY", "")

if not api_key:
    try:
        api_key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        api_key = ""

languages = {
    "English": "English",
    "Urdu": "Urdu",
    "Arabic": "Arabic",
    "Hindi": "Hindi",
    "Spanish": "Spanish",
    "French": "French",
    "German": "German",
    "Chinese": "Chinese"
}

language = st.sidebar.selectbox(
    "Choose Output Language",
    list(languages.keys())
)


# ================= GEMINI AI =================

def ask_gemini(prompt):

    if not api_key:
        st.error("Please enter your Gemini API key in Settings.")
        return None

    try:
        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt
        )

        if response.text:
            return response.text

        st.error("Gemini returned an empty response.")
        return None

    except Exception as error:
        st.error(f"Gemini API Error: {error}")
        return None


# ================= YOUTUBE TRANSCRIPT =================

def get_youtube_text(url):

    try:
        match = re.search(
            r"(?:v=|youtu\.be/|shorts/)([a-zA-Z0-9_-]{11})",
            url
        )

        if not match:
            st.error("Please enter a valid YouTube URL.")
            return None

        video_id = match.group(1)

        transcript_api = YouTubeTranscriptApi()

        transcript = transcript_api.fetch(
            video_id,
            languages=["en", "ur"]
        )

        return " ".join(
            item.text for item in transcript
        )

    except Exception as error:
        st.error(
            "Could not retrieve the YouTube transcript. "
            "The video may not have accessible captions."
        )
        st.caption(str(error))
        return None


# ================= WEBSITE READER =================

def get_website_text(url):

    try:
        if not url.startswith(("http://", "https://")):
            st.error("Please enter a valid website URL.")
            return None

        response = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=20
        )

        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        for tag in soup(
            ["script", "style", "nav", "footer", "header", "noscript"]
        ):
            tag.decompose()

        return soup.get_text(separator=" ", strip=True)

    except Exception as error:
        st.error(f"Website reading error: {error}")
        return None


# ================= DOCUMENT READER =================

def read_document(uploaded_file):

    filename = uploaded_file.name.lower()

    try:
        if filename.endswith(".pdf"):

            pdf = PdfReader(uploaded_file)

            return "\n".join(
                page.extract_text() or ""
                for page in pdf.pages
            )

        elif filename.endswith(".docx"):

            document = Document(uploaded_file)

            return "\n".join(
                paragraph.text
                for paragraph in document.paragraphs
            )

        elif filename.endswith(".txt"):

            return uploaded_file.getvalue().decode(
                "utf-8",
                errors="ignore"
            )

        elif filename.endswith(".pptx"):

            presentation = Presentation(uploaded_file)
            slide_text = []

            for number, slide in enumerate(
                presentation.slides, start=1
            ):
                slide_text.append(f"\nSlide {number}")

                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slide_text.append(shape.text)

            return "\n".join(slide_text)

        return None

    except Exception as error:
        st.error(f"Document reading error: {error}")
        return None


# ================= AUDIO GENERATOR =================

def create_audio(text, selected_language):

    language_codes = {
        "English": "en",
        "Urdu": "ur",
        "Arabic": "ar",
        "Hindi": "hi",
        "Spanish": "es",
        "French": "fr",
        "German": "de",
        "Chinese": "zh-CN"
    }

    buffer = io.BytesIO()

    tts = gTTS(
        text=text,
        lang=language_codes[selected_language]
    )

    tts.write_to_fp(buffer)
    buffer.seek(0)

    return buffer.getvalue()


# ================= VIDEO GENERATOR =================

def create_video(script, selected_language):

    audio_bytes = create_audio(script, selected_language)

    with tempfile.TemporaryDirectory() as temp_dir:

        audio_path = os.path.join(temp_dir, "audio.mp3")
        silent_path = os.path.join(temp_dir, "slides.mp4")
        final_path = os.path.join(temp_dir, "video.mp4")

        with open(audio_path, "wb") as file:
            file.write(audio_bytes)

        duration = MP3(audio_path).info.length

        sentences = [
            item.strip()
            for item in re.split(r"(?<=[.!?؟۔])\s+", script)
            if item.strip()
        ]

        if not sentences:
            sentences = [script]

        slides = [
            " ".join(sentences[i:i + 3])
            for i in range(0, len(sentences), 3)
        ]

        width, height = 1280, 720
        fps = 1
        total_frames = max(1, math.ceil(duration) + 1)

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

        process = subprocess.Popen(
            [
                ffmpeg, "-y",
                "-f", "rawvideo",
                "-vcodec", "rawvideo",
                "-s", f"{width}x{height}",
                "-pix_fmt", "rgb24",
                "-r", str(fps),
                "-i", "-",
                "-an",
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                silent_path
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE
        )

        try:
            for frame_number in range(total_frames):

                slide_index = min(
                    int(frame_number * len(slides) / total_frames),
                    len(slides) - 1
                )

                image = Image.new(
                    "RGB",
                    (width, height),
                    (24, 35, 60)
                )

                draw = ImageDraw.Draw(image)

                title_font = ImageFont.load_default(size=48)
                body_font = ImageFont.load_default(size=34)

                draw.text(
                    (60, 55),
                    "STUDYSPACE AI",
                    fill="white",
                    font=title_font
                )

                draw.text(
                    (60, 135),
                    f"SLIDE {slide_index + 1}",
                    fill=(120, 210, 255),
                    font=body_font
                )

                wrapped = textwrap.fill(
                    slides[slide_index],
                    width=48
                )

                draw.multiline_text(
                    (60, 230),
                    wrapped,
                    fill="white",
                    font=body_font,
                    spacing=18
                )

                process.stdin.write(image.tobytes())

        finally:
            process.stdin.close()

        error_output = process.stderr.read()
        return_code = process.wait()

        if return_code != 0:
            raise Exception(
                error_output.decode("utf-8", errors="ignore")[-1500:]
            )

        subprocess.run(
            [
                ffmpeg, "-y",
                "-i", silent_path,
                "-i", audio_path,
                "-c:v", "copy",
                "-c:a", "aac",
                "-shortest",
                "-movflags", "+faststart",
                final_path
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE
        )

        with open(final_path, "rb") as file:
            return file.read()


# ================= ADD STUDY MATERIAL =================

st.markdown("---")
st.subheader("📖 Add Your Study Material")

source_type = st.radio(
    "Choose your source",
    [
        "YouTube Link",
        "Website Link",
        "Upload Documents",
        "Paste Notes"
    ],
    horizontal=True
)


# -------- YOUTUBE LINK --------

if source_type == "YouTube Link":

    url = st.text_input(
        "Paste YouTube Video URL"
    )

    if st.button("Load YouTube Content"):

        if url.strip():
            with st.spinner("Getting YouTube transcript..."):

                result = get_youtube_text(url)

                if result and result.strip():
                    st.session_state.source_text = result
                    st.session_state.source_name = "YouTube Video"
                    st.success("YouTube content loaded!")


# -------- WEBSITE LINK --------

elif source_type == "Website Link":

    url = st.text_input(
        "Paste Website URL"
    )

    if st.button("Load Website Content"):

        if url.strip():
            with st.spinner("Reading website..."):

                result = get_website_text(url)

                if result and result.strip():
                    st.session_state.source_text = result
                    st.session_state.source_name = "Website"
                    st.success("Website content loaded!")


# -------- DOCUMENT UPLOAD --------

elif source_type == "Upload Documents":

    uploaded_files = st.file_uploader(
        "Upload your study documents",
        type=["pdf", "docx", "txt", "pptx"],
        accept_multiple_files=True
    )

    if uploaded_files:

        for file in uploaded_files:
            st.write(f"📄 {file.name}")

        if st.button("Process Documents"):

            documents = []

            with st.spinner("Reading documents..."):

                for file in uploaded_files:

                    result = read_document(file)

                    if result and result.strip():
                        documents.append(
                            f"\nDOCUMENT: {file.name}\n{result}"
                        )

            if documents:
                st.session_state.source_text = "\n".join(documents)
                st.session_state.source_name = "Uploaded Documents"

                st.success(
                    f"{len(documents)} document(s) processed successfully!"
                )
            else:
                st.error("No readable text found in the documents.")


# -------- PASTE NOTES --------

elif source_type == "Paste Notes":

    notes = st.text_area(
        "Paste your study notes here",
        height=220
    )

    if st.button("Use My Notes"):

        if notes.strip():
            st.session_state.source_text = notes
            st.session_state.source_name = "Pasted Notes"
            st.success("Your notes have been added!")
        else:
            st.warning("Please paste your notes first.")


# ================= SOURCE PREVIEW =================

if st.session_state.source_text:

    st.markdown("---")

    st.success(
        f"Study material ready: {st.session_state.source_name}"
    )

    st.caption(
        f"Characters loaded: {len(st.session_state.source_text)}"
    )

    with st.expander("Preview Study Material"):
        st.write(st.session_state.source_text[:5000])

    if st.button("Clear Current Study Material"):

        for key, value in defaults.items():
            st.session_state[key] = value

        st.rerun()


# ================= GET CONTENT =================

def get_content():

    content = st.session_state.source_text

    if not content.strip():
        st.warning(
            "Please add a YouTube link, website, document or notes first."
        )
        return None

    if len(content) > 30000:
        st.info(
            "The first 30,000 characters will be used for this generation."
        )
        content = content[:30000]

    return content


# ================= STUDY TOOLS =================

st.markdown("---")
st.subheader("✨ AI Study Tools")

tab1, tab2, tab3, tab4, tab5 = st.tabs(
    [
        "📝 Summary",
        "❓ Quiz",
        "🗂️ Flashcards",
        "🎧 Audio Overview",
        "🎬 Video Overview"
    ]
)


# ================= SUMMARY =================

with tab1:

    st.write("Generate an easy-to-understand summary.")

    if st.button("Generate Summary"):

        content = get_content()

        if content:

            prompt = f"""
            Create a clear and organized summary in {language}.

            Use simple language, headings and bullet points.
            Include important concepts and definitions.
            Do not invent facts or add information outside the source.

            STUDY MATERIAL:
            {content}
            """

            with st.spinner("Generating summary..."):

                result = ask_gemini(prompt)

                if result:
                    st.session_state.summary = result

    if st.session_state.summary:

        st.markdown(st.session_state.summary)

        st.download_button(
            "Download Summary",
            data=st.session_state.summary,
            file_name="study_summary.txt",
            mime="text/plain"
        )


# ================= QUIZ =================

with tab2:

    st.write("Test your knowledge with MCQs.")

    quiz_count = st.selectbox(
        "Number of Questions",
        [5, 10, 15],
        key="quiz_count"
    )

    if st.button("Generate Quiz"):

        content = get_content()

        if content:

            prompt = f"""
            Create {quiz_count} multiple-choice questions
            from the study material in {language}.

            Each question must have:
            - Four options A, B, C and D
            - One correct answer
            - A short explanation

            Use only the supplied study material.

            STUDY MATERIAL:
            {content}
            """

            with st.spinner("Creating quiz..."):

                result = ask_gemini(prompt)

                if result:
                    st.session_state.quiz = result

    if st.session_state.quiz:

        st.markdown(st.session_state.quiz)

        st.download_button(
            "Download Quiz",
            data=st.session_state.quiz,
            file_name="study_quiz.txt",
            mime="text/plain"
        )


# ================= FLASHCARDS =================

with tab3:

    st.write("Create flashcards for quick revision.")

    count = st.selectbox(
        "Number of Flashcards",
        [5, 10, 15, 20],
        key="flashcard_count"
    )

    if st.button("Generate Flashcards"):

        content = get_content()

        if content:

            prompt = f"""
            Create {count} useful study flashcards in {language}.

            Format each card as:

            CARD 1
            Question:
            Answer:

            Keep questions short and answers clear.
            Use only the provided material.

            STUDY MATERIAL:
            {content}
            """

            with st.spinner("Creating flashcards..."):

                result = ask_gemini(prompt)

                if result:
                    st.session_state.flashcards = result

    if st.session_state.flashcards:

        st.markdown(st.session_state.flashcards)

        st.download_button(
            "Download Flashcards",
            data=st.session_state.flashcards,
            file_name="flashcards.txt",
            mime="text/plain"
        )


# ================= AUDIO OVERVIEW =================

with tab4:

    st.write("Turn your study material into an audio lesson.")

    if st.button("Generate Audio Overview"):

        content = get_content()

        if content:

            prompt = f"""
            Create an engaging educational audio narration in {language}.

            Start with an introduction.
            Explain important concepts clearly.
            Use a conversational teaching style.
            End with a short conclusion.
            Write narration only, without stage directions.

            STUDY MATERIAL:
            {content}
            """

            with st.spinner("Preparing audio script..."):

                script = ask_gemini(prompt)

                if script:

                    st.session_state.audio_script = script

                    try:
                        audio = create_audio(script, language)
                        st.session_state.audio_file = audio
                        st.success("Audio overview created!")

                    except Exception as error:
                        st.error(f"Audio error: {error}")

    if st.session_state.audio_script:

        with st.expander("View Audio Script"):
            st.write(st.session_state.audio_script)

    if st.session_state.audio_file:

        st.audio(
            st.session_state.audio_file,
            format="audio/mp3"
        )

        st.download_button(
            "Download Audio",
            data=st.session_state.audio_file,
            file_name="audio_overview.mp3",
            mime="audio/mpeg"
        )


# ================= VIDEO OVERVIEW =================

with tab5:

    st.write("Create a narrated educational slide video.")

    st.caption(
        "This feature creates narrated slides, not a fully animated AI video."
    )

    if st.button("Generate Video Overview"):

        content = get_content()

        if content:

            prompt = f"""
            Create a clear educational video narration in {language}.

            Start with an introduction.
            Explain the main ideas in short sections.
            Use simple educational language.
            End with a conclusion.
            Write narration only.

            STUDY MATERIAL:
            {content}
            """

            with st.spinner("Writing video narration..."):

                script = ask_gemini(prompt)

                if script:

                    try:

                        with st.spinner("Creating narrated slides..."):

                            video = create_video(script, language)

                            st.session_state.video_file = video

                        st.success("Video overview created!")

                    except Exception as error:
                        st.error(f"Video error: {error}")

    if st.session_state.video_file:

        st.video(st.session_state.video_file)

        st.download_button(
            "Download Video",
            data=st.session_state.video_file,
            file_name="video_overview.mp4",
            mime="video/mp4"
        )


# ================= FOOTER =================

st.markdown("---")

st.caption(
    "StudySpace AI | Learn Smarter. Study Better. 📚"
)
