import streamlit as st
import os
import re
import io
import textwrap
import tempfile
import subprocess
import requests

from bs4 import BeautifulSoup
from google import genai
from gtts import gTTS
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

from youtube_transcript_api import YouTubeTranscriptApi


# ---------------- PAGE CONFIG ----------------

st.set_page_config(
    page_title="StudySpace AI",
    page_icon="📚",
    layout="wide"
)

st.title("📚 StudySpace AI")
st.write("Your personal AI learning and study assistant.")
st.markdown("---")


# ---------------- API KEY ----------------

st.sidebar.header("⚙️ Settings")

api_key = st.sidebar.text_input(
    "Enter Gemini API Key",
    type="password"
)

if not api_key:
    try:
        api_key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        api_key = None


# ---------------- LANGUAGE ----------------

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


# ---------------- GEMINI FUNCTION ----------------

def ask_gemini(prompt):

    if not api_key:
        st.error("Please enter your Gemini API key in Settings.")
        return None

    try:
        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )

        return response.text

    except Exception as e:
        st.error(f"Gemini API Error: {e}")
        return None


# ---------------- YOUTUBE TRANSCRIPT ----------------

def get_youtube_text(url):

    try:
        match = re.search(
            r"(?:v=|youtu\.be/|shorts/)([a-zA-Z0-9_-]{11})",
            url
        )

        if not match:
            return None

        video_id = match.group(1)

        transcript_api = YouTubeTranscriptApi()

        transcript = transcript_api.fetch(
            video_id,
            languages=["en", "ur"]
        )

        text = " ".join(
            snippet.text for snippet in transcript
        )

        return text

    except Exception as e:
        st.error(
            "Could not get YouTube transcript. "
            "The video may not have captions available."
        )
        return None


# ---------------- WEBSITE TEXT ----------------

def get_website_text(url):

    try:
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
            ["script", "style", "nav", "footer", "header"]
        ):
            tag.decompose()

        text = soup.get_text(
            separator=" ",
            strip=True
        )

        return text

    except Exception as e:
        st.error(f"Website Error: {e}")
        return None


# ---------------- SOURCE INPUT ----------------

st.subheader("📖 Add Your Study Material")

source_type = st.radio(
    "Choose Source Type",
    [
        "YouTube Link",
        "Website Link",
        "Paste Notes"
    ],
    horizontal=True
)

source_text = ""

if source_type == "YouTube Link":

    youtube_url = st.text_input(
        "Paste YouTube Video URL"
    )

    if st.button("Load YouTube Content"):

        if youtube_url:
            with st.spinner("Getting video transcript..."):
                source_text = get_youtube_text(youtube_url)

                if source_text:
                    st.session_state["source_text"] = source_text
                    st.success("YouTube content loaded!")

elif source_type == "Website Link":

    website_url = st.text_input(
        "Paste Website URL"
    )

    if st.button("Load Website Content"):

        if website_url:
            with st.spinner("Reading website..."):
                source_text = get_website_text(website_url)

                if source_text:
                    st.session_state["source_text"] = source_text
                    st.success("Website content loaded!")

else:

    pasted_notes = st.text_area(
        "Paste your notes here",
        height=200
    )

    if st.button("Use My Notes"):

        if pasted_notes.strip():
            st.session_state["source_text"] = pasted_notes
            st.success("Your notes have been added!")


# ---------------- SOURCE PREVIEW ----------------

if "source_text" not in st.session_state:
    st.session_state["source_text"] = ""

if st.session_state["source_text"]:

    with st.expander("View Study Material"):
        st.write(st.session_state["source_text"][:5000])

    st.caption(
        f"Characters loaded: {len(st.session_state['source_text'])}"
    )


# ---------------- CONTENT CHECK ----------------

def get_content():

    content = st.session_state.get(
        "source_text",
        ""
    )

    if not content.strip():
        st.warning("Please add study material first.")
        return None

    if len(content) > 30000:
        content = content[:30000]

    return content


# ---------------- MAIN FEATURES ----------------

st.markdown("---")

st.subheader("✨ Study Tools")

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📝 Summary",
    "❓ Quiz",
    "🗂️ Flashcards",
    "🎧 Audio Overview",
    "🎬 Video Overview"
])


# ---------------- SUMMARY ----------------

with tab1:

    st.write("Generate an easy-to-understand summary.")

    if st.button("Generate Summary"):

        content = get_content()

        if content:

            prompt = f"""
            Read the following study material carefully.

            Create a clear and well-organized summary.

            Requirements:
            - Use simple language.
            - Include important points.
            - Use headings and bullet points.
            - Do not add information that is not in the source.
            - Write in {language}.

            Study Material:
            {content}
            """

            with st.spinner("Generating summary..."):

                result = ask_gemini(prompt)

                if result:
                    st.session_state["summary"] = result

    if st.session_state.get("summary"):

        st.markdown(st.session_state["summary"])

        st.download_button(
            "Download Summary",
            data=st.session_state["summary"],
            file_name="study_summary.txt",
            mime="text/plain"
        )


# ---------------- QUIZ ----------------

with tab2:

    st.write("Test your knowledge with AI-generated MCQs.")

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
            from the following study material.

            Write in {language}.

            Each question must have:
            - Four options: A, B, C, D
            - One correct answer
            - A short explanation

            Clearly show the correct answer after each question.

            Only use information from the source.

            Study Material:
            {content}
            """

            with st.spinner("Creating your quiz..."):

                result = ask_gemini(prompt)

                if result:
                    st.session_state["quiz"] = result

    if st.session_state.get("quiz"):

        st.markdown(st.session_state["quiz"])

        st.download_button(
            "Download Quiz",
            data=st.session_state["quiz"],
            file_name="study_quiz.txt",
            mime="text/plain"
        )


# ---------------- FLASHCARDS ----------------

with tab3:

    st.write("Create flashcards for quick revision.")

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
            from the following material.

            Write in {language}.

            Format:

            Card 1
            Question:
            Answer:

            Card 2
            Question:
            Answer:

            Keep questions short and answers clear.
            Use only the provided material.

            Study Material:
            {content}
            """

            with st.spinner("Creating flashcards..."):

                result = ask_gemini(prompt)

                if result:
                    st.session_state["flashcards"] = result

    if st.session_state.get("flashcards"):

        st.markdown(st.session_state["flashcards"])

        st.download_button(
            "Download Flashcards",
            data=st.session_state["flashcards"],
            file_name="flashcards.txt",
            mime="text/plain"
        )


# ---------------- AUDIO OVERVIEW ----------------

with tab4:

    st.write(
        "Turn your study material into a narrated audio overview."
    )

    if st.button("Generate Audio Overview"):

        content = get_content()

        if content:

            prompt = f"""
            Create a natural and engaging audio narration
            explaining the following study material.

            Requirements:
            - Use a conversational teaching style.
            - Explain important concepts clearly.
            - Start with a short introduction.
            - End with a brief conclusion.
            - Write in {language}.
            - Do not include stage directions.

            Study Material:
            {content}
            """

            with st.spinner("Preparing audio script..."):

                script = ask_gemini(prompt)

                if script:

                    st.session_state["audio_script"] = script

                    try:

                        lang_codes = {
                            "English": "en",
                            "Urdu": "ur",
                            "Arabic": "ar",
                            "Hindi": "hi",
                            "Spanish": "es",
                            "French": "fr",
                            "German": "de",
                            "Chinese": "zh-CN"
                        }

                        audio = gTTS(
                            text=script,
                            lang=lang_codes[language]
                        )

                        audio_buffer = io.BytesIO()
                        audio.write_to_fp(audio_buffer)
                        audio_buffer.seek(0)

                        st.session_state["audio_file"] = (
                            audio_buffer.getvalue()
                        )

                        st.success("Audio overview created!")

                    except Exception as e:
                        st.error(f"Audio Error: {e}")

    if st.session_state.get("audio_script"):

        with st.expander("View Audio Script"):
            st.write(st.session_state["audio_script"])

    if st.session_state.get("audio_file"):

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


# ---------------- VIDEO OVERVIEW ----------------

with tab5:

    st.write(
        "Create a narrated slide-style video from your study material."
    )

    if st.button("Generate Video Overview"):

        content = get_content()

        if content:

            prompt = f"""
            Create a short educational video narration
            based on the following study material.

            Requirements:
            - Give a short introduction.
            - Explain the main ideas in simple language.
            - Divide the explanation into short sections.
            - End with a conclusion.
            - Write in {language}.

            Study Material:
            {content}
            """

            with st.spinner("Writing video narration..."):

                script = ask_gemini(prompt)

                if script:

                    try:

                        lang_codes = {
                            "English": "en",
                            "Urdu": "ur",
                            "Arabic": "ar",
                            "Hindi": "hi",
                            "Spanish": "es",
                            "French": "fr",
                            "German": "de",
                            "Chinese": "zh-CN"
                        }

                        with tempfile.TemporaryDirectory() as temp_dir:

                            audio_path = os.path.join(
                                temp_dir,
                                "narration.mp3"
                            )

                            silent_video = os.path.join(
                                temp_dir,
                                "silent.mp4"
                            )

                            final_video = os.path.join(
                                temp_dir,
                                "video_overview.mp4"
                            )

                            tts = gTTS(
                                text=script,
                                lang=lang_codes[language]
                            )

                            tts.save(audio_path)

                            # Create slide text

                            paragraphs = [
                                p.strip()
                                for p in re.split(
                                    r"(?<=[.!?])\s+",
                                    script
                                )
                                if p.strip()
                            ]

                            slides = [
                                " ".join(paragraphs[i:i+3])
                                for i in range(
                                    0,
                                    len(paragraphs),
                                    3
                                )
                            ]

                            if not slides:
                                slides = [script]

                            width = 1280
                            height = 720
                            fps = 1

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
                                    silent_video
                                ],
                                stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE
                            )

                            for index, slide_text in enumerate(slides):

                                image = Image.new(
                                    "RGB",
                                    (width, height),
                                    (24, 35, 60)
                                )

                                draw = ImageDraw.Draw(image)

                                font = ImageFont.load_default(
                                    size=36
                                )

                                title_font = ImageFont.load_default(
                                    size=48
                                )

                                draw.text(
                                    (60, 50),
                                    "STUDYSPACE AI",
                                    fill="white",
                                    font=title_font
                                )

                                draw.text(
                                    (60, 130),
                                    f"Slide {index + 1}",
                                    fill=(120, 210, 255),
                                    font=font
                                )

                                wrapped = textwrap.fill(
                                    slide_text,
                                    width=48
                                )

                                draw.multiline_text(
                                    (60, 230),
                                    wrapped,
                                    fill="white",
                                    font=font,
                                    spacing=20
                                )

                                frame = image.convert("RGB")

                                # Display each slide for 4 seconds
                                for _ in range(4):
                                    process.stdin.write(
                                        frame.tobytes()
                                    )

                            process.stdin.close()
                            process.wait()

                            if process.returncode != 0:
                                raise Exception(
                                    "Could not create video slides."
                                )

                            # Combine narration with video

                            subprocess.run(
                                [
                                    ffmpeg,
                                    "-y",
                                    "-i", silent_video,
                                    "-i", audio_path,
                                    "-c:v", "copy",
                                    "-c:a", "aac",
                                    "-shortest",
                                    final_video
                                ],
                                check=True,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE
                            )

                            with open(final_video, "rb") as f:
                                video_bytes = f.read()

                            st.session_state["video_file"] = video_bytes

                        st.success("Video overview created!")

                    except Exception as e:
                        st.error(f"Video Error: {e}")

    if st.session_state.get("video_file"):

        st.video(st.session_state["video_file"])

        st.download_button(
            "Download Video",
            data=st.session_state["video_file"],
            file_name="video_overview.mp4",
            mime="video/mp4"
        )


# ---------------- FOOTER ----------------

st.markdown("---")

st.caption(
    "StudySpace AI | Learn smarter, study better. 📚"
)
