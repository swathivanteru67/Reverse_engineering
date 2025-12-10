import os
import ast
import mimetypes
import shutil
import stat
from git import Repo
from git.exc import GitCommandError
from langchain_nvidia_ai_endpoints import ChatNVIDIA
import json
import importlib
import re

class GitReverseEngineeringAgent:
    def __init__(self, repo_url, clone_dir="cloned_repo", api_key=None, model=None):
        self.repo_url = repo_url
        self.clone_dir = clone_dir
        self.language = None
        self.file_structure = []
        self.analysis_result = {}
        self.llm = None
        self.api_key = api_key or os.getenv("NVIDIA_API_KEY")
        self.model = model or os.getenv('NVIDIA_MODEL', 'qwen/qwen3-next-80b-a3b-instruct')
        self._initialize_llm()

    def _initialize_llm(self):
        """Initialize NVIDIA LLM (mandatory)."""
        try:
            self.llm = ChatNVIDIA(
                model=self.model,
                api_key=self.api_key,
                temperature=0.7,
                max_completion_tokens=2048,
            )
            print("NVIDIA LLM initialized successfully")
            print(f"Using model: {self.model}")
            # If the SDK exposes available models, print a hint so user can pick the right one
            try:
                if hasattr(ChatNVIDIA, 'available_models'):
                    avail = ChatNVIDIA.available_models()
                    print(f"Available NVIDIA models (sample): {avail[:10]}")
            except Exception:
                pass
        except Exception as e:
            err_str = str(e)
            print(f"\n{'='*60}")
            print(f"Error: Could not initialize NVIDIA LLM")
            print(f"{'='*60}")
            print(f"Details: {err_str}")
            print(f"\nPossible causes:")
            print(f"  1. Invalid API key - check your NVIDIA_API_KEY in secrets.toml")
            print(f"  2. Wrong model name - current model: {self.model}")
            print(f"  3. API endpoint unreachable - check internet connection")
            print(f"  4. Model not available in your account - try a different model")
            print(f"\nCommon NVIDIA models:")
            print(f"  - meta-llama2-70b-chat-v1")
            print(f"  - mistral-large")
            print(f"  - llama2-70b")
            print(f"  - mixtral-8x7b-instruct-v01")
            print(f"\nSet NVIDIA_MODEL environment variable to try a different model.")
            print(f"{'='*60}\n")
            raise

    def clone_repo(self):
        """Clone the Git repository; remove existing folder with robust Windows handling."""
        if os.path.exists(self.clone_dir):
            print(f"Directory '{self.clone_dir}' already exists. Removing it for fresh clone...")
            try:
                # Attempt initial removal
                shutil.rmtree(self.clone_dir, onerror=self._on_rm_error)
                print(f"Successfully removed existing '{self.clone_dir}' directory.")
            except Exception as e:
                print(f"Initial removal failed: {e}")
                # Make files writable and retry
                try:
                    for root, dirs, files in os.walk(self.clone_dir, topdown=False):
                        for name in files:
                            fp = os.path.join(root, name)
                            try:
                                os.chmod(fp, stat.S_IWRITE)
                            except Exception:
                                pass
                        for name in dirs:
                            dp = os.path.join(root, name)
                            try:
                                os.chmod(dp, stat.S_IWRITE)
                            except Exception:
                                pass
                    shutil.rmtree(self.clone_dir, onerror=self._on_rm_error)
                    print(f"Successfully removed '{self.clone_dir}' after permission changes.")
                except Exception as e2:
                    print(f"Permission error removing {self.clone_dir}: {e2}")
                    # Windows-specific: use PowerShell to force remove if on Windows
                    if os.name == 'nt':
                        try:
                            import subprocess
                            subprocess.run(
                                ['powershell', '-Command', f'Remove-Item -Recurse -Force "{self.clone_dir}" -ErrorAction SilentlyContinue'],
                                capture_output=True,
                                timeout=10
                            )
                            print(f"Successfully removed '{self.clone_dir}' using PowerShell.")
                        except Exception as e3:
                            print(f"PowerShell removal also failed: {e3}")
                            # Fallback: use timestamped directory
                            import time
                            alt_clone_dir = f"{self.clone_dir}_{int(time.time())}"
                            print(f"Using alternative clone directory: {alt_clone_dir}")
                            self.clone_dir = alt_clone_dir
                    else:
                        # Non-Windows: use timestamped directory
                        import time
                        alt_clone_dir = f"{self.clone_dir}_{int(time.time())}"
                        print(f"Using alternative clone directory: {alt_clone_dir}")
                        self.clone_dir = alt_clone_dir
        
        try:
            Repo.clone_from(self.repo_url, self.clone_dir)
            print(f"Repository cloned to {self.clone_dir}")
        except GitCommandError as ge:
            print(f"Git clone failed: {ge}")
            print("If the destination folder exists or a file is locked, try removing it manually and re-running the script.")
            raise

    def _on_rm_error(self, func, path, exc_info):
        """Error handler for rmtree: attempt to make the file writable then retry."""
        try:
            os.chmod(path, stat.S_IWRITE)
            func(path)
        except Exception as e:
            print(f"Could not remove {path}: {e}")

    def detect_language(self):
        """Detect main language based on file extensions."""
        extensions = {}
        for root, _, files in os.walk(self.clone_dir):
            for file in files:
                ext = os.path.splitext(file)[1].lower()
                if ext:
                    extensions[ext] = extensions.get(ext, 0) + 1

        if not extensions:
            self.language = "Unknown"
        else:
            main_ext = max(extensions, key=extensions.get)
            if main_ext == ".py":
                self.language = "Python"
            elif main_ext in [".java"]:
                self.language = "Java"
            elif main_ext in [".cs"]:
                self.language = ".NET"
            else:
                self.language = f"Unknown ({main_ext})"

        return self.language

    def list_files(self):
        """List all files under clone_dir."""
        self.file_structure = []
        for root, _, files in os.walk(self.clone_dir):
            for file in files:
                self.file_structure.append(os.path.join(root, file))

    def analyze_python_code(self):
        """Analyze Python files using AST to extract classes and functions."""
        classes = []
        functions = []
        code_samples = {}

        for file_path in self.file_structure:
            if file_path.endswith('.py'):
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                        tree = ast.parse(content, filename=file_path)
                        for node in ast.walk(tree):
                            if isinstance(node, ast.ClassDef):
                                classes.append(node.name)
                            elif isinstance(node, ast.FunctionDef):
                                functions.append(node.name)
                        if len(content) < 5000:
                            code_samples[file_path] = content
                except Exception as e:
                    print(f"Error analyzing {file_path}: {e}")

        self.analysis_result = {
            'classes': classes,
            'functions': functions,
            'code_samples': code_samples
        }

    def analyze_with_llm(self):
        """Use NVIDIA LLM to provide intelligent code analysis (mandatory)."""
        if not self.analysis_result.get('code_samples'):
            return None
        try:
            samples = list(self.analysis_result['code_samples'].items())[:2]
            prompt = f"""Analyze the following code repository structure and provide insights:\n\nLanguage Detected: {self.language}\nTotal Classes: {len(self.analysis_result.get('classes', []))}\nTotal Functions: {len(self.analysis_result.get('functions', []))}\nTop Classes: {', '.join(self.analysis_result.get('classes', [])[:5])}\n\n"""
            for file_path, code in samples:
                prompt += f"\n### File: {file_path}\n```\n{code[:2000]}\n```\n"
            prompt += """\nPlease provide:\n1. A brief summary of what this codebase does\n2. Key architectural patterns detected\n3. Main functionality and purpose\n4. Potential areas of improvement\n"""
            print('\nAnalyzing with NVIDIA LLM...')
            response = self.llm.invoke(prompt)
            return response.content if hasattr(response, 'content') else str(response)
        except Exception as e:
            err_str = str(e)
            print(f"\n{'='*60}")
            print(f"Error during LLM analysis: {e}")
            print(f"{'='*60}")
            if '404' in err_str or 'Not Found' in err_str:
                print(f"\n404 Error - The model '{self.model}' was not found.")
                print(f"\nThis typically means:")
                print(f"  1. The model name is incorrect or doesn't exist")
                print(f"  2. Your NVIDIA API key doesn't have access to this model")
                print(f"  3. The NVIDIA API endpoint is temporarily unavailable")
                print(f"\nTry changing the model in the Streamlit sidebar.")
            print(f"{'='*60}\n")
            self.analysis_result['llm_error'] = err_str
            raise

    def generate_detailed_report(self):
        """Build a rich, structured analysis dictionary used to render the report."""
        metadata = {
            'repo_url': self.repo_url,
            'language': self.language,
            'total_files': len(self.file_structure),
            'classes': self.analysis_result.get('classes', []),
            'functions': self.analysis_result.get('functions', []),
        }
        deps = []
        for p in self.file_structure:
            base = os.path.basename(p).lower()
            if base in ('requirements.txt', 'requirements-min.txt'):
                try:
                    with open(p, 'r', encoding='utf-8') as fh:
                        deps += [ln.strip() for ln in fh if ln.strip() and not ln.startswith('#')]
                except Exception:
                    pass
            if base == 'setup.py':
                deps.append('setup.py (inspect manually)')
        code_samples = self.analysis_result.get('code_samples', {})
        notable_files = []
        for fp, content in code_samples.items():
            notable_files.append({'path': fp, 'chars': len(content)})
        notable_files = sorted(notable_files, key=lambda x: -x['chars'])[:10]
        heuristics = []
        if 'tests' in ' '.join(self.file_structure).lower():
            heuristics.append('Contains tests — good candidate for automated checks')
        if any('docker' in f.lower() for f in self.file_structure):
            heuristics.append('Contains Docker assets — may have containerized workflow')
        
        # Use LLM analysis (mandatory)
        llm_summary = self.analysis_result.get('llm_insights')
        
        report_struct = {
            'metadata': metadata,
            'dependencies': deps,
            'notable_files': notable_files,
            'heuristics': heuristics,
            'ai_summary': llm_summary,
        }
        return report_struct


    def _extract_schema_from_sql(self, sql_text):
        """Simple parser for CREATE TABLE statements to extract columns and FKs."""
        tables = {}
        # Normalize spacing
        text = sql_text
        # Find CREATE TABLE blocks
        for match in re.finditer(r"CREATE\s+TABLE\s+(IF\s+NOT\s+EXISTS\s+)?`?(?P<name>[\w_]+)`?\s*\((?P<body>.*?)\)\s*;", text, re.IGNORECASE | re.DOTALL):
            name = match.group('name')
            body = match.group('body')
            cols = []
            fks = []
            for line in body.split(','):
                ln = line.strip()
                # column definition
                col_match = re.match(r"`?(?P<col>[\w_]+)`?\s+(?P<type>[^\s,]+)", ln)
                if col_match:
                    cols.append(col_match.group('col'))
                # foreign key
                fk_match = re.search(r"FOREIGN\s+KEY\s*\((`?[\w_]+`?)\)\s+REFERENCES\s+`?(?P<reftable>[\w_]+)`?\s*\((`?[\w_]+`?)\)", ln, re.IGNORECASE)
                if fk_match:
                    fks.append({'from': fk_match.group(1).strip('`'), 'to_table': fk_match.group('reftable')})
            tables[name] = {'columns': cols, 'fks': fks}
        return tables

    def collect_schemas(self):
        """Scan repository files for SQL schema and Pydantic/SQLAlchemy ORM models; return combined tables dict."""
        tables = {}
        for fp in self.file_structure:
            base = os.path.basename(fp).lower()
            if base.endswith('.sql'):
                try:
                    with open(fp, 'r', encoding='utf-8') as f:
                        sql = f.read()
                        t = self._extract_schema_from_sql(sql)
                        tables.update(t)
                except Exception:
                    pass
            # Parse Pydantic BaseModel and SQLAlchemy models
            if fp.endswith('.py'):
                try:
                    with open(fp, 'r', encoding='utf-8') as f:
                        content = f.read()
                        
                        # Detect Pydantic BaseModel classes
                        for pydantic_match in re.finditer(r"class\s+(?P<name>\w+)\s*\(.*BaseModel.*\):", content):
                            cname = pydantic_match.group('name')
                            class_body_start = pydantic_match.end()
                            class_body_end = len(content)
                            for next_match in re.finditer(r"^class\s", content[class_body_start:], re.MULTILINE):
                                class_body_end = class_body_start + next_match.start()
                                break
                            class_body = content[class_body_start:class_body_end]
                            cols = []
                            # Match field definitions: field_name: type or field_name: type = default
                            for field_match in re.finditer(r"(?:^\s+)?(?P<field>\w+)\s*:\s*(?P<type>[^\s=\n]+)", class_body, re.MULTILINE):
                                field_name = field_match.group('field')
                                field_type = field_match.group('type')
                                if not field_name.startswith('_') and field_name not in ('def', 'class'):
                                    cols.append({'name': field_name, 'type': field_type})
                            if cols:
                                tables[cname.lower()] = {'columns': cols, 'fks': []}
                        
                        # Detect SQLAlchemy ORM classes
                        for sqlalchemy_match in re.finditer(r"class\s+(?P<name>\w+)\s*\(.*Base.*\):", content):
                            cname = sqlalchemy_match.group('name')
                            class_body_start = sqlalchemy_match.end()
                            class_body_end = len(content)
                            for next_match in re.finditer(r"^class\s", content[class_body_start:], re.MULTILINE):
                                class_body_end = class_body_start + next_match.start()
                                break
                            class_body = content[class_body_start:class_body_end]
                            cols = []
                            # Match: field_name = Column(Type, ...) or Column(type=Type)
                            for col_match in re.finditer(r"(?P<name>\w+)\s*=\s*Column\s*\(\s*(?P<type>[^,\)]+)", class_body, re.IGNORECASE):
                                col_name = col_match.group('name')
                                col_type = col_match.group('type').strip().split('(')[0]  # Get base type
                                cols.append({'name': col_name, 'type': col_type})
                            if cols:
                                tables[cname.lower()] = {'columns': cols, 'fks': []}
                except Exception:
                    pass
        return tables

    def generate_er_diagram_mermaid(self):
        """Generate a Mermaid ER diagram as a string (no Graphviz needed)."""
        tables = self.collect_schemas()
        if not tables:
            return None
        
        mermaid_lines = ['erDiagram']
        
        for tname, meta in tables.items():
            cols = meta.get('columns', [])
            if cols:
                col_str = ' || '.join([f"{col.get('name', col) if isinstance(col, dict) else col} : {col.get('type', '') if isinstance(col, dict) else ''}" for col in cols])
                mermaid_lines.append(f'    {tname.upper()} {{')
                for col in cols:
                    col_name = col.get('name', col) if isinstance(col, dict) else col
                    col_type = col.get('type', '') if isinstance(col, dict) else ''
                    mermaid_lines.append(f'        {col_type} {col_name}')
                mermaid_lines.append('    }')
        
        # Add relationships
        for tname, meta in tables.items():
            for fk in meta.get('fks', []):
                to_table = fk.get('to_table')
                if to_table:
                    mermaid_lines.append(f'    {tname.upper()} ||--|| {to_table.upper()} : ""')
        
        return '\n'.join(mermaid_lines)

    def generate_audio_summary(self, text=None, out_path='project_summary.wav'):
        """Generate an audio summary (WAV) using pyttsx3. Returns path or None."""
        try:
            pyttsx3 = importlib.import_module('pyttsx3')
        except Exception:
            print('pyttsx3 not available; skipping audio generation.')
            return None
        try:
            engine = pyttsx3.init()
            engine.setProperty('rate', 150)
            engine.setProperty('volume', 0.9)
            if text is None:
                struct = self.generate_detailed_report()
                text = f"Repository {struct['metadata']['repo_url']}. Detected language: {struct['metadata']['language']}. "
                text += f"Found {struct['metadata']['total_files']} files, {len(struct['metadata']['classes'])} classes and {len(struct['metadata']['functions'])} functions. "
                if struct['ai_summary']:
                    text += f"Summary: {struct['ai_summary']}"
            engine.save_to_file(text, out_path)
            engine.runAndWait()
            print(f'Audio summary written to {out_path}')
            return out_path
        except Exception as e:
            print(f'Failed to create audio summary: {e}')
            return None

    def run_analysis(self):
        """Run complete analysis pipeline."""
        self.clone_repo()
        self.detect_language()
        self.list_files()
        if self.language == 'Python':
            self.analyze_python_code()
            llm_insights = self.analyze_with_llm()
            self.analysis_result['llm_insights'] = llm_insights
        else:
            self.analysis_result = {'info': 'Analysis for non-Python languages is a placeholder.'}

    def generate_report(self):
        """Generate a Markdown report."""
        struct = self.generate_detailed_report()
        report_lines = ["# Reverse Engineering Report", ""]
        report_lines.append(f"**Repository URL:** {struct['metadata']['repo_url']}")
        report_lines.append(f"**Detected Language:** {struct['metadata']['language']}")
        report_lines.append(f"**LLM Analysis Used:** Yes (NVIDIA - Mandatory)")
        report_lines.append('\n## File Structure')
        for file in self.file_structure[:200]:
            report_lines.append(f"- {file}")
        report_lines.append('\n## Code Analysis')
        report_lines.append(f"- **Classes Found:** {len(struct['metadata']['classes'])}")
        if struct['metadata']['classes']:
            report_lines.append(f"  - {', '.join(struct['metadata']['classes'][:10])}")
        report_lines.append(f"- **Functions Found:** {len(struct['metadata']['functions'])}")
        if struct['metadata']['functions']:
            report_lines.append(f"  - {', '.join(struct['metadata']['functions'][:10])}")
        
        if struct.get('ai_summary'):
            report_lines.append('\n## AI-Powered Analysis (NVIDIA LLM)')
            report_lines.append(struct['ai_summary'])
        report_lines.append('\n## Dependencies')
        if struct['dependencies']:
            for d in struct['dependencies'][:50]:
                report_lines.append(f"- {d}")
        else:
            report_lines.append('- No dependency file detected')
        report_lines.append('\n## Notable Files')
        for nf in struct['notable_files']:
            report_lines.append(f"- {nf['path']} ({nf['chars']} characters)")
        report_lines.append('\n## Heuristics')
        for h in struct['heuristics']:
            report_lines.append(f"- {h}")
        report_content = '\n'.join(report_lines)
        with open('git_reverse_engineering_report.md', 'w', encoding='utf-8') as f:
            f.write(report_content)
        print('Report generated: git_reverse_engineering_report.md')
        

    def interactive_chatbot(self):
        """Start an interactive chatbot for asking questions about the codebase.

        Uses the NVIDIA LLM if available; otherwise falls back to simple local
        code search over parsed code samples and class names.
        """
        print("\nInteractive chatbot — ask questions about classes (type 'exit' to quit).\n")

        if not self.analysis_result.get('code_samples') and not self.analysis_result.get('classes'):
            print("No analysis data available. Run the analysis first (agent.run_analysis()).")
            return

        while True:
            try:
                q = input('Question (or "exit"): ').strip()
            except (EOFError, KeyboardInterrupt):
                print('\nExiting chatbot.')
                break
            if not q:
                continue
            if q.lower() in ('exit', 'quit'):
                print('Exiting chatbot.')
                break

            # Use LLM for query (mandatory)
            samples = list(self.analysis_result.get('code_samples', {}).items())[:3]
            sample_text = ''
            for path, code in samples:
                sample_text += f"\nFile: {path}\n{code[:1500]}\n"

            prompt = (
                "You are an assistant for a Python codebase. Answer the user's question referencing the code.\n"
                f"Repository: {self.repo_url}\n"
                f"Question: {q}\n\n"
                "Available classes: " + ', '.join(self.analysis_result.get('classes', [])[:50]) + "\n\n"
                "Code samples:\n" + sample_text + "\n"
                "Provide a concise answer and reference filenames or class names when possible."
            )
            try:
                resp = self.llm.invoke(prompt)
                out = resp.content if hasattr(resp, 'content') else str(resp)
                print('\n' + out + '\n')
                continue
            except Exception as e:
                print(f"LLM error: {e}")
                raise




