from flask import Flask, request, send_file, jsonify
from werkzeug.utils import secure_filename
import os
import uuid
from moviepy import VideoFileClip
import tempfile
import shutil
import yt_dlp

app = Flask(__name__)

# Configurações
ALLOWED_EXTENSIONS = {'mp4', 'avi', 'mov', 'mkv', 'wmv', 'flv', 'webm'}
MAX_CONTENT_LENGTH = 500 * 1024 * 1024  # 500MB máximo

app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH


def allowed_file(filename):
    """Verifica se o arquivo tem uma extensão permitida."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def extract_audio(video_path, output_path):
    """Extrai o áudio de um arquivo de vídeo."""
    video = VideoFileClip(video_path)
    audio = video.audio
    
    if audio is None:
        raise ValueError("O vídeo não contém áudio")
    
    audio.write_audiofile(output_path)
    video.close()
    
    return output_path


def download_video_from_url(url, output_dir):
    """Baixa um vídeo de uma URL (YouTube, TikTok, Reels, etc.) e retorna o caminho do arquivo."""
    unique_id = str(uuid.uuid4())
    output_template = os.path.join(output_dir, f"{unique_id}_%(title)s.%(ext)s")
    
    ydl_opts = {
        'format': 'best[ext=mp4]/best',
        'outtmpl': output_template,
        'noplaylist': True,
        'quiet': True,
        'no_warnings': True,
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        video_title = info.get('title', 'video')
        video_ext = info.get('ext', 'mp4')
        video_path = os.path.join(output_dir, f"{unique_id}_{video_title}.{video_ext}")
        
        # Encontra o arquivo baixado (pode ter nome diferente)
        for file in os.listdir(output_dir):
            if file.startswith(unique_id):
                video_path = os.path.join(output_dir, file)
                break
        
        return video_path, video_title


@app.route('/', methods=['GET'])
def index():
    """Endpoint de boas-vindas com instruções de uso."""
    return jsonify({
        'message': 'API de Extração de Áudio de Vídeo',
        'endpoints': {
            '/extract-audio': {
                'método': 'POST',
                'descrição': 'Extrai áudio de um arquivo de vídeo enviado',
                'parâmetro': 'video (arquivo de vídeo)',
                'formatos_aceitos': list(ALLOWED_EXTENSIONS),
                'formato_saída': 'MP3',
                'exemplo': 'curl -X POST -F "video=@seu_video.mp4" http://localhost:5000/extract-audio --output audio.mp3'
            },
            '/extract-audio-url': {
                'método': 'POST',
                'descrição': 'Extrai áudio de um vídeo via URL (YouTube, TikTok, Reels, etc.)',
                'parâmetro': 'url (link do vídeo)',
                'plataformas_suportadas': ['YouTube', 'TikTok', 'Instagram Reels', 'Twitter/X', 'Facebook', 'Vimeo', 'e mais...'],
                'formato_saída': 'MP3',
                'exemplo': 'curl -X POST -H "Content-Type: application/json" -d \'{"url":"https://youtube.com/watch?v=..."}\' http://localhost:5000/extract-audio-url --output audio.mp3'
            }
        }
    })


@app.route('/extract-audio', methods=['POST'])
def extract_audio_endpoint():
    """
    Endpoint para extrair áudio de um vídeo.
    
    Recebe um arquivo de vídeo via POST e retorna o áudio extraído em formato MP3.
    """
    # Verifica se um arquivo foi enviado
    if 'video' not in request.files:
        return jsonify({'erro': 'Nenhum arquivo de vídeo enviado. Use o campo "video".'}), 400
    
    video_file = request.files['video']
    
    # Verifica se o arquivo tem nome
    if video_file.filename == '':
        return jsonify({'erro': 'Nenhum arquivo selecionado'}), 400
    
    # Verifica se o formato é permitido
    if not allowed_file(video_file.filename):
        return jsonify({
            'erro': f'Formato de arquivo não suportado. Formatos aceitos: {", ".join(ALLOWED_EXTENSIONS)}'
        }), 400
    
    # Cria diretório temporário para processamento
    temp_dir = tempfile.mkdtemp()
    
    try:
        # Salva o arquivo de vídeo temporariamente
        filename = secure_filename(video_file.filename)
        unique_id = str(uuid.uuid4())
        video_path = os.path.join(temp_dir, f"{unique_id}_{filename}")
        video_file.save(video_path)
        
        # Define o caminho do arquivo de áudio de saída
        audio_filename = os.path.splitext(filename)[0] + '.mp3'
        audio_path = os.path.join(temp_dir, f"{unique_id}_{audio_filename}")
        
        # Extrai o áudio
        extract_audio(video_path, audio_path)
        
        # Envia o arquivo de áudio para download
        return send_file(
            audio_path,
            mimetype='audio/mpeg',
            as_attachment=True,
            download_name=audio_filename
        )
    
    except ValueError as e:
        return jsonify({'erro': str(e)}), 400
    
    except Exception as e:
        return jsonify({'erro': f'Erro ao processar o vídeo: {str(e)}'}), 500
    
    finally:
        # Limpa os arquivos temporários após um delay
        # Nota: Em produção, considere usar uma tarefa em background para limpeza
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except:
            pass


@app.route('/health', methods=['GET'])
def health_check():
    """Endpoint para verificar se a API está funcionando."""
    return jsonify({'status': 'ok', 'message': 'API está funcionando corretamente'})


@app.route('/extract-audio-url', methods=['POST'])
def extract_audio_from_url():
    """
    Endpoint para extrair áudio de um vídeo via URL.
    
    Suporta: YouTube, TikTok, Instagram Reels, Twitter/X, Facebook, Vimeo, etc.
    Recebe uma URL via JSON e retorna o áudio extraído em formato MP3.
    """
    data = request.get_json()
    
    if not data or 'url' not in data:
        return jsonify({'erro': 'URL não fornecida. Envie JSON com campo "url".'}), 400
    
    url = data['url']
    
    if not url or not isinstance(url, str):
        return jsonify({'erro': 'URL inválida'}), 400
    
    # Cria diretório temporário para processamento
    temp_dir = tempfile.mkdtemp()
    
    try:
        # Baixa o vídeo da URL
        video_path, video_title = download_video_from_url(url, temp_dir)
        
        # Define o caminho do arquivo de áudio de saída
        safe_title = secure_filename(video_title) or 'audio'
        audio_filename = f"{safe_title}.mp3"
        audio_path = os.path.join(temp_dir, audio_filename)
        
        # Extrai o áudio
        extract_audio(video_path, audio_path)
        
        # Envia o arquivo de áudio para download
        return send_file(
            audio_path,
            mimetype='audio/mpeg',
            as_attachment=True,
            download_name=audio_filename
        )
    
    except yt_dlp.utils.DownloadError as e:
        return jsonify({'erro': f'Não foi possível baixar o vídeo: {str(e)}'}), 400
    
    except ValueError as e:
        return jsonify({'erro': str(e)}), 400
    
    except Exception as e:
        return jsonify({'erro': f'Erro ao processar o vídeo: {str(e)}'}), 500
    
    finally:
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except:
            pass


@app.route('/extract-audio-local', methods=['POST'])
def extract_audio_from_local():
    """
    Endpoint para extrair áudio de um vídeo local.
    
    Recebe o caminho do arquivo no PC e retorna o áudio extraído em formato MP3.
    """
    data = request.get_json()
    
    if not data or 'path' not in data:
        return jsonify({'erro': 'Caminho não fornecido. Envie JSON com campo "path".'}), 400
    
    video_path = data['path']
    
    # Verifica se o arquivo existe
    if not os.path.exists(video_path):
        return jsonify({'erro': f'Arquivo não encontrado: {video_path}'}), 404
    
    # Verifica se é um arquivo (não uma pasta)
    if not os.path.isfile(video_path):
        return jsonify({'erro': 'O caminho especificado não é um arquivo'}), 400
    
    # Verifica se o formato é permitido
    if not allowed_file(video_path):
        return jsonify({
            'erro': f'Formato de arquivo não suportado. Formatos aceitos: {", ".join(ALLOWED_EXTENSIONS)}'
        }), 400
    
    # Cria diretório temporário para o áudio
    temp_dir = tempfile.mkdtemp()
    
    try:
        # Define o caminho do arquivo de áudio de saída
        filename = os.path.basename(video_path)
        audio_filename = os.path.splitext(filename)[0] + '.mp3'
        audio_path = os.path.join(temp_dir, audio_filename)
        
        # Extrai o áudio
        extract_audio(video_path, audio_path)
        
        # Envia o arquivo de áudio para download
        return send_file(
            audio_path,
            mimetype='audio/mpeg',
            as_attachment=True,
            download_name=audio_filename
        )
    
    except ValueError as e:
        return jsonify({'erro': str(e)}), 400
    
    except Exception as e:
        return jsonify({'erro': f'Erro ao processar o vídeo: {str(e)}'}), 500
    
    finally:
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except:
            pass


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)