import os
import re
import io
import math
import textwrap
import tempfile
import subprocess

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


# ==================================================
# PAGE CONFIGURATION
# ==================================================

st.set_page_config(
    page_title="StudySpace AI",
    page_icon="📚",
    layout="wide"
)

st.title("📚 StudySpace AI")
st.write(
    "Your personal AI study companion. "
    "Turn links, documents and notes into learning resources."
)


# ==================================================
# SESSION STATE
# ==================================================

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


# ==================================================
# SIDEBAR SETTINGS
# ==================================================

st.sidebar.header("⚙️ Settings")

api_key = st.sidebar.text_input(
    "Gemini API Key",
    type="password",
    help="You can also save GEMINI_API_KEY in Streamlit Secrets."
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

st.sidebar.caption(
    "Your selected language is used for summaries, quizzes, "
    "flashcards and narration scripts."
)


# ==================================================
# GEMINI AI FUNCTION
# ==================================================

def ask_gemini(prompt):

    if not api_key:
        st.error(
            "Gemini API key is missing. "
            "Enter it in the sidebar or add it to Streamlit Secrets."
        )
        return None

    try:
        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )

        if response.text:
            return response.text

        st.error("Gemini returned an empty response.")
        return None

    except Exception as error:
        st.error(f"Gemini API Error: {error}")
        return None


# ==================================================
# YOUTUBE TRANSCRIPT
# ==================================================

def get_youtube_text(url):

    try:
        match = re.search(
            r"(?:v=|youtu\.be/|shorts/)([a-zA-Z0-9_-]{11})",
            url
        )

        if not match:
            st.error("Please enter a valid YouTube video link.")
            return None

        video_id = match.group(1)

        transcript_api = YouTubeTranscriptApi()

        transcript = transcript_api.fetch(
            video_id,
            languages=["en", "ur"]
        )

        text = " ".join(
            item.text for item in transcript
        )

        return text

    except Exception as error:
        st.error(
            "Could not retrieve the YouTube transcript. "
            "The video may not have accessible captions."
        )
        st.caption(str(error))
        return None


# ==================================================
# WEBSITE TEXT EXTRACTION
# ==================================================

def get_website_text(url):

    try:
        if not url.startswith(("http://", "https://")):
            st.error("Please enter a valid website URL.")
            return None

        headers = {
            "User-Agent": "Mozilla/5.0"
        }

        response = requests.get(
            url,
            headers=headers,
            timeout=20
        )

        response.raise_for_status()

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        for tag in soup(
            ["script", "style", "nav", "footer", "header", "noscript"]
        ):
            tag.decompose()

        text = soup.get_text(
            separator=" ",
            strip=True
        )

        return text

    except Exception as error:
        st.error(f"Website reading error: {error}")
        return None


# ==================================================
# DOCUMENT READER
# ==================================================

def read_document(uploaded_file):

    filename = uploaded_file.name.lower()

    try:

        if filename.endswith(".pdf"):

            pdf = PdfReader(uploaded_file)

            pages = []

            for page in pdf.pages:
                pages.append(page.extract_text() or "")

            return "\n".join(pages)

        elif filename.endswith(".docx"):

            document = Document(uploaded_file)

            paragraphs = [
                paragraph.text
                for paragraph in document.paragraphs
            ]

            return "\n".join(paragraphs)

        elif filename.endswith(".txt"):

            return uploaded_file.getvalue().decode(
                "utf-8",
                errors="ignore"
            )

        elif filename.endswith(".pptx"):

            presentation = Presentation(uploaded_file)

            slide_text = []

            for slide_number, slide in enumerate(
                presentation.slides,
                start=1
            ):

                slide_text.append(
                    f"\nSlide {slide_number}"
                )

                for shape in slide.shapes:

                    if hasattr(shape, "text") and shape.text.strip():
                        slide_text.append(shape.text)

            return "\n".join(slide_text)

        else:
            return None

    except Exception as error:
        st.error(
            f"Could not read {uploaded_file.name}: {error}"
        )
        return None


# ==================================================
# AUDIO GENERATION
# ==================================================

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

    audio_buffer = io.BytesIO()

    tts = gTTS(
        text=text,
        lang=language_codes[selected_language]
    )

    tts.write_to_fp(audio_buffer)

    audio_buffer.seek(0)

    return audio_buffer.getvalue()


# ==================================================
# VIDEO GENERATION
# ==================================================

def create_video(script, selected_language):

    audio_bytes = create_audio(
        script,
        selected_language
    )

    with tempfile.TemporaryDirectory() as temp_dir:

        audio_path = os.path.join(
            temp_dir,
            "narration.mp3"
        )

        silent_video_path = os.path.join(
            temp_dir,
            "slides.mp4"
        )

        final_video_path = os.path.join(
            temp_dir,
            "video_overview.mp4"
        )

        with open(audio_path, "wb") as audio_file:
            audio_file.write(audio_bytes)

        audio_duration = MP3(audio_path).info.length

        paragraphs = [
            part.strip()
            for part in re.split(
                r"(?<=[.!?؟۔])\s+",
                script
            )
            if part.strip()
        ]

        if not paragraphs:
            paragraphs = [script]

        slides = [
            " ".join(paragraphs[index:index + 3])
            for index in range(0, len(paragraphs), 3)
        ]

        width = 1280
        height = 720
        fps = 1

        total_frames = max(
            1,
            math.ceil(audio_duration) + 1
        )

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

        process = subprocess.Popen(
            [
                ffmpeg,
                "-y",
                "-f", "rawvideo",
                "-vcodec", "rawvideo",
                "-s", f"{width}x{height}",
                "-pix_fmt", "rgb24",
                "-r", str(fps),
                "-i", "-",
                "-an",
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                silent_video_path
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

                slide_text = slides[slide_index]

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

                wrapped_text = textwrap.fill(
                    slide_text,
                    width=48
                )

                draw.multiline_text(
                    (60, 230),
                    wrapped_text,
                    fill="white",
                    font=body_font,
                    spacing=18
                )

                process.stdin.write(
                    image.tobytes()
                )

        finally:
            process.stdin.close()

        error_output = process.stderr.read()
        return_code = process.wait()

        if return_code != 0:
            raise Exception(
                error_output.decode(
                    "utf-8",
                    errors="ignore"
                )[-1500:]
            )

        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i", silent_video_path,
                "-i", audio_path,
                "-c:v", "copy",
                "-c:a", "aac",
                "-shortest",
                "-movflags", "+faststart",
                final_video_path
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE
        )

        with open(final_video_path, "rb") as video_file:
            return video_file.read()


# ==================================================
# ADD STUDY MATERIAL
# ==================================================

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


# ---------------- YOUTUBE ----------------

if source_type == "YouTube Link":

    youtube_url = st.text_input(
        "Paste YouTube video URL",
        placeholder="https://www.youtube.com/watch?v=..."
    )

    if st.button("Load YouTube Content"):

        if youtube_url.strip():

            with st.spinner("Getting YouTube transcript..."):

                result = get_youtube_text(youtube_url)

                if result and result.strip():

                    st.session_state["source_text"] = result
                    st.session_state["source_name"] = "YouTube Video"

                    st.success("YouTube content loaded successfully!")

        else:
            st.warning("Please paste a YouTube link.")


# ---------------- WEBSITE ----------------

elif source_type == "Website Link":

    website_url = st.text_input(
        "Paste website URL",
        placeholder="https://example.com"
    )

    if st.button("Load Website Content"):

        if website_url.strip():

            with st.spinner("Reading website content..."):

                result = get_website_text(website_url)

                if result and result.strip():

                    st.session_state["source_text"] = result
                    st.session_state["source_name"] = "Website"

                    st.success("Website content loaded successfully!")

        else:
            st.warning("Please paste a website URL.")


# ---------------- DOCUMENT UPLOAD ----------------

elif source_type == "Upload Documents":

    uploaded_files = st.file_uploader(
        "Upload your study documents",
        type=["pdf", "docx", "txt", "pptx"],
        accept_multiple_files=True,
        help="Supported formats: PDF, DOCX, TXT and PPTX."
    )

    if uploaded_files:

        st.write("Selected documents:")

        for uploaded_file in uploaded_files:
            st.write(f"📄 {uploaded_file.name}")

        if st.button("Process Documents"):

            all_documents = []

            with st.spinner("Reading your documents..."):

                for uploaded_file in uploaded_files:

                    document_text = read_document(uploaded_file)

                    if document_text and document_text.strip():

                        all_documents.append(
                            f"\n\nDOCUMENT: {uploaded_file.name}\n"
                            f"{document_text}"
                        )

            if all_documents:

                st.session_state["source_text"] = "\n".join(
                    all_documents
                )

                st.session_state["source_name"] = (
                    "Uploaded Documents"
                )

                st.success(
                    f"{len(all_documents)} document(s) processed successfully!"
                )

            else:
                st.error(
                    "No readable text was found in the uploaded documents."
                )


# ---------------- PASTE NOTES ----------------

elif source_type == "Paste Notes":

    pasted_notes = st.text_area(
        "Paste your study notes here",
        height=220,
        placeholder="Paste your notes or study material..."
    )

    if st.button("Use My Notes"):

        if pasted_notes.strip():

            st.session_state["source_text"] = pasted_notes
            st.session_state["source_name"] = "Pasted Notes"

            st.success("Your notes have been added!")

        else:
            st.warning("Please paste your notes first.")


# ==================================================
# SOURCE PREVIEW AND CLEAR
# ==================================================

if st.session_state["source_text"]:

    st.markdown("---")

    st.success(
        f"Study material ready: {st.session_state['source_name']}"
    )

    st.caption(
        f"Characters loaded: {len(st.session_state['source_text'])}"
    )

    with st.expander("Preview Study Material"):
        st.write(
            st.session_state["source_text"][:5000]
        )

    if st.button("Clear Current Study Material"):

        st.session_state["source_text"] = ""
        st.session_state["source_name"] = ""

        st.session_state["summary"] = ""
        st.session_state["quiz"] = ""
        st.session_state["flashcards"] = ""
        st.session_state["audio_script"] = ""
        st.session_state["audio_file"] = None
        st.session_state["video_file"] = None

        st.rerun()


# ==================================================
# GET SOURCE CONTENT
# ==================================================

def get_content():

    content = st.session_state.get(
        "source_text",
        ""
    )

    if not content.strip():
        st.warning(
            "Please add a YouTube link, website, document or notes first."
        )
        return None

    if len(content) > 30000:
        st.info(
            "For this generation, the first 30,000 characters will be used."
        )
        content = content[:30000]

    return content


# ==================================================
# STUDY TOOLS
# ==================================================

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


# ==================================================
# SUMMARY
# ==================================================

with tab1:

    st.write(
        "Generate a clear and easy-to-understand summary."
    )

    if st.button("Generate Summary"):

        content = get_content()

        if content:

            prompt = f"""
            Read the study material carefully.

            Create a well-organized summary in {language}.

            Requirements:
            - Use simple and clear language.
            - Add suitable headings.
            - Include important concepts and definitions.
            - Use bullet points where helpful.
            - Do not invent facts.
            - Keep the summary useful for students.

            STUDY MATERIAL:
            {content}
            """

            with st.spinner("Generating your summary..."):

                result = ask_gemini(prompt)

                if result:
                    st.session_state["summary"] = result

    if st.session_state["summary"]:

        st.markdown(st.session_state["summary"])

        st.download_button(
            "Download Summary",
            data=st.session_state["summary"],
            file_name="study_summary.txt",
            mime="text/plain"
        )


# ==================================================
# QUIZ
# ==================================================

with tab2:

    st.write(
        "Test your understanding with multiple-choice questions."
    )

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
            from the study material.

            Write in {language}.

            For every question:
            - Give four options: A, B, C and D.
            - Provide only one correct answer.
            - Show the correct answer.
            - Add a short explanation.

            Use only the supplied study material.

            STUDY MATERIAL:
            {content}
            """

            with st.spinner("Creating your quiz..."):

                result = ask_gemini(prompt)

                if result:
                    st.session_state["quiz"] = result

    if st.session_state["quiz"]:

        st.markdown(st.session_state["quiz"])

        st.download_button(
            "Download Quiz",
            data=st.session_state["quiz"],
            file_name="study_quiz.txt",
            mime="text/plain"
        )


# ==================================================
# FLASHCARDS
# ==================================================

with tab3:

    st.write(
        "Create question-and-answer flashcards for revision."
    )

    flashcard_count = st.selectbox(
        "Number of Flashcards",
        [5, 10, 15, 20],
        key="flashcard_count"
    )

    if st.button("Generate Flashcards"):

        content = get_content()

        if content:

            prompt = f"""
            Create {flashcard_count} useful study flashcards
            from the supplied material.

            Write in {language}.

            Use this format:

            CARD 1
            Question:
            Answer:

            CARD 2
            Question:
            Answer:

            Keep questions short and answers clear.
            Cover the important concepts.
            Do not add information outside the source.

            STUDY MATERIAL:
            {content}
            """

            with st.spinner("Creating flashcards..."):

                result = ask_gemini(prompt)

                if result:
                    st.session_state["flashcards"] = result

    if st.session_state["flashcards"]:

        st.markdown(st.session_state["flashcards"])

        st.download_button(
            "Download Flashcards",
            data=st.session_state["flashcards"],
            file_name="flashcards.txt",
            mime="text/plain"
        )


# ==================================================
# AUDIO OVERVIEW
# ==================================================

with tab4:

    st.write(
        "Generate a narrated audio lesson from your study material."
    )

    if st.button("Generate Audio Overview"):

        content = get_content()

        if content:

            prompt = f"""
            Create a natural and engaging educational audio narration
            based on the study material.

            Write in {language}.

            Requirements:
            - Start with a friendly introduction.
            - Explain the important concepts clearly.
            - Use a conversational teaching style.
            - Include useful examples only when supported by the source.
            - End with a short conclusion.
            - Write narration only, without stage directions.

            STUDY MATERIAL:
            {content}
            """

            with st.spinner("Preparing your audio overview..."):

                script = ask_gemini(prompt)

                if script:

                    st.session_state["audio_script"] = script

                    try:

                        audio_bytes = create_audio(
                            script,
                            language
                        )

                        st.session_state["audio_file"] = audio_bytes

                        st.success("Audio overview generated!")

                    except Exception as error:
                        st.error(f"Audio generation error: {error}")

    if st.session_state["audio_script"]:

        with st.expander("View Audio Script"):
            st.write(st.session_state["audio_script"])

    if st.session_state["audio_file"]:

        st.audio(
            st.session_state["audio_file"],
            format="audio/mp3"
        )

        st.download_button(
            "Download Audio",
            data=st.session_state["audio_file"],
            file_name="audio_overview.mp3",
            mime="audio/mpeg"
        )


# ==================================================
# VIDEO OVERVIEW
# ==================================================

with tab5:

    st.write(
        "Create a narrated educational slide-style video."
    )

    st.caption(
        "This feature creates educational slides with narration; "
        "it is not a fully animated AI video."
    )

    if st.button("Generate Video Overview"):

        content = get_content()

        if content:

            prompt = f"""
            Create a clear educational video narration
            based on the supplied study material.

            Write in {language}.

            Requirements:
            - Begin with a short introduction.
            - Explain the main ideas in logical sections.
            - Use simple educational language.
            - Keep each section concise.
            - Finish with a conclusion.
            - Write narration only.

            STUDY MATERIAL:
            {content}
            """

            with st.spinner("Creating video narration..."):

                script = ask_gemini(prompt)

                if script:

                    try:

                        with st.spinner(
                            "Creating slides and combining narration..."
                        ):

                            video_bytes = create_video(
                                script,
                                language
                            )

                            st.session_state["video_file"] = video_bytes

                        st.success("Video overview generated!")

                    except Exception as error:
                        st.error(
                            f"Video generation error: {error}"
                        )

    if st.session_state["video_file"]:

        st.video(
            st.session_state["video_file"]
        )

        st.download_button(
            "Download Video",
            data=st.session_state["video_file"],
            file_name="video_overview.mp4",
            mime="video/mp4"
        )


# ==================================================
# FOOTER
# ==================================================

st.markdown("---")

st.caption(
    "StudySpace AI | Learn smarter. Study better. 📚"
)
