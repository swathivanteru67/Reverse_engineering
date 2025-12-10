import streamlit as st
import os
import sys
from reverse_eng import GitReverseEngineeringAgent
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Read default repo from URL query parameter, environment variable, or hardcoded default
params = st.query_params
query_repo = params.get('repo', None)
env_repo = os.getenv('REPO_URL', '')
# Hardcoded default repository (change this value to point to your preferred repo)
hardcoded_repo = "https://github.com/eazybytes/microservices"
default_repo = query_repo or env_repo or hardcoded_repo

# Configure Streamlit page
st.set_page_config(
    page_title="Code Repository Chatbot",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Suppress warnings
import warnings
warnings.filterwarnings("ignore")

# Custom CSS for better styling
st.markdown("""
<style>
    .main {
        padding: 2rem;
    }
    .stChatMessage {
        background-color: #f0f2f6;
        border-radius: 8px;
        padding: 1rem;
        margin: 0.5rem 0;
    }
    .stChatMessage [data-testid="stChatMessageContent"] {
        font-size: 1rem;
        line-height: 1.6;
    }
    .header-title {
        color: #667eea;
        font-size: 2.5rem;
        font-weight: bold;
        margin-bottom: 1rem;
    }
    .info-box {
        background-color: #e8f0fe;
        border-left: 4px solid #667eea;
        padding: 1rem;
        border-radius: 4px;
        margin: 1rem 0;
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if "agent" not in st.session_state:
    st.session_state.agent = None
if "analysis_done" not in st.session_state:
    st.session_state.analysis_done = False
if "messages" not in st.session_state:
    st.session_state.messages = []
if "auto_analyze" not in st.session_state:
    st.session_state.auto_analyze = True  # Enable auto-analysis by default
if "audio_path" not in st.session_state:
    st.session_state.audio_path = None

# Removed: Local search function (LLM is now mandatory)

# Sidebar configuration
with st.sidebar:
    st.header("⚙️ Configuration")
    
    # Repository URL
    repo_url = st.text_input(
        "GitHub Repository URL",
        value=default_repo,
        placeholder="https://github.com/owner/repo.git",
        help="Enter the HTTPS URL of the GitHub repository to analyze"
    )
    
    # API Key is read from Streamlit secrets (secrets.toml) - REQUIRED
    try:
        api_key = st.secrets.get("NVIDIA_API_KEY", "")
    except Exception:
        api_key = ""
    
    if not api_key:
        st.error("❌ NVIDIA API key is REQUIRED!")
        st.info("Add this to `.streamlit/secrets.toml`:\n```\nNVIDIA_API_KEY = 'your-key'\n```")
        st.stop()
    
    st.success("✅ NVIDIA API key: found (using secrets.toml)")
    
    # Model selection
    model = st.selectbox(
        "Select NVIDIA Model",
        [
            "qwen/qwen3-next-80b-a3b-instruct",
            "meta/llama3-70b-instruct",
            "meta/llama-3.1-405b-instruct",
            "meta/llama-3.1-70b-instruct",
            "mistralai/mixtral-8x7b-instruct-v0.1",
            "mistralai/mistral-medium-3-instruct"
        ],
        help="Choose the NVIDIA model for analysis (LLM is required)"
    )
    
    st.divider()
    
    # Audio regeneration button (if analysis is done)
    if st.session_state.analysis_done:
        if st.button("🔊 Generate Audio Summary", use_container_width=True):
            with st.spinner("Generating audio summary..."):
                try:
                    audio_path = st.session_state.agent.generate_audio_summary()
                    if audio_path and os.path.exists(audio_path):
                        st.session_state.audio_path = audio_path
                        st.success("✅ Audio summary generated!")
                        st.rerun()
                    else:
                        st.warning("⚠️ Audio generation failed")
                except Exception as e:
                    st.error(f"❌ Error generating audio: {str(e)}")

    # Auto-analyze on startup
    if not st.session_state.analysis_done and st.session_state.auto_analyze:
        with st.spinner("🔄 Analyzing repository... This may take a few minutes"):
            try:
                st.session_state.agent = GitReverseEngineeringAgent(
                    repo_url=repo_url,
                    clone_dir="cloned_repo",
                    api_key=api_key,
                    model=model
                )
                st.session_state.agent.run_analysis()
                st.session_state.analysis_done = True
                st.session_state.messages = []
                
                # Auto-generate audio summary
                try:
                    audio_path = st.session_state.agent.generate_audio_summary()
                    if audio_path and os.path.exists(audio_path):
                        st.session_state.audio_path = audio_path
                        st.success("✅ Analysis complete! Audio summary generated.")
                    else:
                        st.success("✅ Analysis complete!")
                except Exception as e:
                    st.success("✅ Analysis complete! (Audio generation failed)")
                    print(f"Audio generation error: {e}")
                
                st.balloons()
            except Exception as e:
                st.error(f"❌ Error during auto-analysis: {str(e)}")
                st.session_state.analysis_done = False
                st.session_state.auto_analyze = False
    
    # Manual analyze button
    if st.button("🔍 Re-Analyze Repository", use_container_width=True):
        if not repo_url:
            st.error("Please enter a repository URL")
        else:
            with st.spinner("🔄 Analyzing repository... This may take a few minutes"):
                try:
                    st.session_state.agent = GitReverseEngineeringAgent(
                        repo_url=repo_url,
                        clone_dir="cloned_repo",
                        api_key=api_key,
                        model=model
                    )
                    st.session_state.agent.run_analysis()
                    st.session_state.analysis_done = True
                    st.session_state.messages = []
                    
                    # Auto-generate audio summary
                    try:
                        audio_path = st.session_state.agent.generate_audio_summary()
                        if audio_path and os.path.exists(audio_path):
                            st.session_state.audio_path = audio_path
                            st.success("✅ Analysis complete! Audio summary generated.")
                        else:
                            st.success("✅ Analysis complete!")
                    except Exception as e:
                        st.success("✅ Analysis complete! (Audio generation failed)")
                        print(f"Audio generation error: {e}")
                    
                    st.balloons()
                except Exception as e:
                    st.error(f"❌ Error during analysis: {str(e)}")
                    st.session_state.analysis_done = False

# If a repo was supplied via query param or REPO_URL env, run analysis automatically
if default_repo and not st.session_state.analysis_done:
    try:
        with st.spinner("🔄 Auto-analyzing repository from parameter... This may take a few minutes"):
            st.session_state.agent = GitReverseEngineeringAgent(
                repo_url=default_repo,
                clone_dir="cloned_repo",
                api_key=api_key,
                model=model
            )
            st.session_state.agent.run_analysis()
            st.session_state.analysis_done = True
            st.session_state.messages = []
            
            # Auto-generate audio summary
            try:
                audio_path = st.session_state.agent.generate_audio_summary()
                if audio_path and os.path.exists(audio_path):
                    st.session_state.audio_path = audio_path
                    st.success("✅ Auto-analysis complete! Audio summary generated.")
                else:
                    st.success("✅ Auto-analysis complete!")
            except Exception as e:
                st.success("✅ Auto-analysis complete! (Audio generation failed)")
                print(f"Audio generation error: {e}")
            
            st.balloons()
    except Exception as e:
        st.error(f"❌ Error during auto-analysis: {str(e)}")

# Main content area
st.markdown('<div class="header-title">🤖 Code Repository Chatbot</div>', unsafe_allow_html=True)

if not st.session_state.analysis_done:
    if st.session_state.auto_analyze:
        # Show loading state while auto-analyzing
        st.info("🔄 **Auto-analyzing repository on startup...**\n\nPlease wait, this may take 2-5 minutes.")
    else:
        st.warning(
            "⚠️ **Analysis required to proceed**\n\n"
            "Click the **'Re-Analyze Repository'** button in the sidebar to analyze a codebase."
        )

else:
    agent = st.session_state.agent
    
    # Audio player section (if audio was generated)
    if st.session_state.audio_path and os.path.exists(st.session_state.audio_path):
        st.subheader("🔊 Audio Summary")
        with open(st.session_state.audio_path, 'rb') as audio_file:
            st.audio(audio_file, format='audio/wav')
        
        # Download button for audio
        with open(st.session_state.audio_path, 'rb') as audio_file:
            st.download_button(
                label="📥 Download Audio Summary",
                data=audio_file.read(),
                file_name="project_summary.wav",
                mime="audio/wav",
                use_container_width=True
            )
        st.divider()
    
    # Display analysis summary
    with st.expander("📊 Analysis Summary", expanded=False):
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Language", agent.language or "Unknown")
        with col2:
            st.metric("Total Files", len(agent.file_structure or []))
        with col3:
            classes_count = len(agent.analysis_result.get('classes', []))
            st.metric("Classes Found", classes_count)
        with col4:
            functions_count = len(agent.analysis_result.get('functions', []))
            st.metric("Functions Found", functions_count)

    # Detailed report section
    with st.expander("📝 Detailed Report", expanded=False):
        report = agent.generate_detailed_report()
        st.markdown(f"**Repository URL:** {report['metadata']['repo_url']}")
        st.markdown(f"**Detected Language:** {report['metadata']['language']}")
        st.markdown(f"**Total Files:** {report['metadata']['total_files']}")
        st.markdown(f"**Classes Found:** {len(report['metadata']['classes'])}")
        st.markdown(f"**Functions Found:** {len(report['metadata']['functions'])}")
        st.markdown("---")
        st.markdown("### Dependencies")
        if report['dependencies']:
            st.markdown("\n".join([f"- {dep}" for dep in report['dependencies']]))
        else:
            st.markdown("- No dependency file detected")
        st.markdown("---")
        st.markdown("### Notable Files")
        for nf in report['notable_files']:
            st.markdown(f"- `{nf['path']}` ({nf['chars']} characters)")
        st.markdown("---")
        st.markdown("### Heuristics")
        for h in report['heuristics']:
            st.markdown(f"- {h}")
        st.markdown("---")
        if report['ai_summary']:
            st.markdown("### AI-Powered Analysis")
            st.markdown(report['ai_summary'])
        else:
            st.info("ℹ️ No AI summary available (LLM not enabled or processing)")

    # Database schemas section with ER diagram
    with st.expander("🗂️ Entity-Relationship Diagram", expanded=False):
        tables = agent.collect_schemas()
        if tables:
            st.markdown("#### Visual Schema Overview")
            
            # Create responsive grid of tables
            num_tables = len(tables)
            cols_per_row = min(3, max(1, num_tables))
            
            sorted_tables = sorted(tables.items())
            for row_idx in range(0, len(sorted_tables), cols_per_row):
                cols = st.columns(cols_per_row)
                for col_idx, col_container in enumerate(cols):
                    if row_idx + col_idx < len(sorted_tables):
                        tname, meta = sorted_tables[row_idx + col_idx]
                        cols_list = meta.get('columns', [])
                        
                        # Create elegant table visualization
                        table_html = f"""
                        <div style="border: 2px solid #667eea; border-radius: 8px; overflow: hidden; background: white; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
                            <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 12px; font-weight: bold; font-size: 1.1em; text-align: center;">
                                📊 {tname.upper()}
                            </div>
                            <div style="padding: 12px;">
                        """
                        
                        if cols_list:
                            table_html += '<table style="width: 100%; border-collapse: collapse;">'
                            for col_item in cols_list:
                                col_name = col_item.get('name', col_item) if isinstance(col_item, dict) else col_item
                                col_type = col_item.get('type', '') if isinstance(col_item, dict) else ''
                                table_html += f'<tr style="border-bottom: 1px solid #eee;"><td style="padding: 8px; font-weight: bold; color: #333; width: 60%;">{col_name}</td><td style="padding: 8px; color: #666; font-size: 0.9em; text-align: right;">{col_type}</td></tr>'
                            table_html += '</table>'
                        else:
                            table_html += '<p style="color: #999; font-style: italic; margin: 0;">No columns detected</p>'
                        
                        # Add foreign keys info with better styling
                        fks = meta.get('fks', [])
                        if fks:
                            table_html += '<div style="padding-top: 12px; margin-top: 8px; border-top: 2px solid #eee;"><div style="font-weight: bold; color: #667eea; font-size: 0.95em; margin-bottom: 6px;">🔗 Relations:</div>'
                            for fk in fks:
                                table_html += f'<div style="font-size: 0.85em; color: #555; padding: 4px 0;">→ <span style="color: #667eea; font-weight: 500;">{fk.get("to_table", "unknown").upper()}</span></div>'
                            table_html += '</div>'
                        
                        table_html += "</div></div>"
                        with col_container:
                            st.markdown(table_html, unsafe_allow_html=True)
            
            st.markdown("---")
            st.markdown("#### Detailed Reference")
            
            # Create a more readable detailed table
            for tname in sorted(tables.keys()):
                with st.expander(f"📋 {tname.upper()}", expanded=False):
                    meta = tables[tname]
                    cols_list = meta.get('columns', [])
                    
                    if cols_list:
                        col_data = []
                        for col_item in cols_list:
                            col_name = col_item.get('name', col_item) if isinstance(col_item, dict) else col_item
                            col_type = col_item.get('type', '') if isinstance(col_item, dict) else 'Unknown'
                            col_data.append({'Column': col_name, 'Type': col_type})
                        
                        import pandas as pd
                        df = pd.DataFrame(col_data)
                        st.dataframe(df, use_container_width=True)
                    else:
                        st.info("No columns detected")
                    
                    # Foreign keys
                    fks = meta.get('fks', [])
                    if fks:
                        st.markdown("**Foreign Key Relationships:**")
                        for fk in fks:
                            st.markdown(f"- `{fk['from']}` references `{fk['to_table']}`")
        else:
            st.info("No database schemas detected.")

    # Chat interface
    st.subheader("💬 Ask About Your Code")
    # Display chat history
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    # Chat input
    if prompt := st.chat_input("Ask a question about the codebase..."):
        if not agent:
            st.error("Please analyze a repository first")
        else:
            st.session_state.messages.append({
                "role": "user",
                "content": prompt
            })
            with st.chat_message("user"):
                st.markdown(prompt)
            with st.chat_message("assistant"):
                with st.spinner("Thinking..."):
                    try:
                        samples = list(agent.analysis_result.get('code_samples', {}).items())[:3]
                        sample_text = ''
                        for path, code in samples:
                            sample_text += f"\nFile: {path}\n{code[:1500]}\n"
                        llm_prompt = (
                            "You are an expert code analyst and Python architect. Answer the user's question about the codebase comprehensively.\n\n"
                            f"Repository: {agent.repo_url}\n"
                            f"Language: {agent.language}\n"
                            f"User Question: {prompt}\n\n"
                            "Available classes: " + ', '.join(agent.analysis_result.get('classes', [])[:50]) + "\n"
                            "Available functions: " + ', '.join(agent.analysis_result.get('functions', [])[:50]) + "\n\n"
                            "Code samples:\n" + sample_text + "\n"
                            "Instructions:\n"
                            "- If asked for an explanation: provide detailed explanation of what the code does, its purpose, and how it works\n"
                            "- If asked for a summary: provide a concise overview of the file/class/function\n"
                            "- Always reference specific class/function names and files when relevant\n"
                            "- Provide code snippets when explaining complex logic\n"
                            "- Be thorough but clear in your explanations"
                        )
                        response = agent.llm.invoke(llm_prompt)
                        answer = response.content if hasattr(response, 'content') else str(response)
                        st.markdown(answer)
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": answer
                        })
                    except Exception as e:
                        error_msg = f"⚠️ Error generating response: {str(e)}"
                        st.error(error_msg)
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": error_msg
                        })

# Footer
st.divider()
st.markdown("""
<div style="text-align: center; color: #666; font-size: 0.9rem; padding: 1rem;">
    <p>🚀 Code Repository Chatbot v1.0 | Powered by NVIDIA LLM & LangChain</p>
    
</div>
""", unsafe_allow_html=True)
