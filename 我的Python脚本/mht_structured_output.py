import os
import re 
import email
import html
import zipfile 
from bs4 import BeautifulSoup

# ---------- 常量与辅助函数 ----------

INVALID_CHARS_PATTERN = r'[<>:"/\\|?*\x00-\x1F\x7F]'

def clean_filename(filename):
    """ 
    清洗文件名，去除 Windows 不允许的特殊字符和控制字符。 
    将非法字符替换为空字符串，去除首尾空格和点号。
    """ 
    cleaned_name = re.sub(INVALID_CHARS_PATTERN, '', filename) 
    cleaned_name = cleaned_name.strip(' .') 
    if not cleaned_name: 
        cleaned_name = "untitled"
    return cleaned_name

def extract_text_with_bold_brackets(soup): 
    """提取文本，将 <b>/<strong> 标签内容用 【】 括起来""" 
    for tag in soup.find_all(['b', 'strong']): 
        inner_text = tag.get_text() 
        new_node = soup.new_string(f"【{inner_text}】") 
        tag.replace_with(new_node) 
    text = soup.get_text(separator='\n', strip=True) 
    text = html.unescape(text) 
    # 清理 【】 附近多余的空格 
    text = re.sub(r'【\s+', '【', text) 
    text = re.sub(r'\s+】', '】', text) 
    return text

# ---------- 核心提取函数（修改版） ----------

def decode_with_fallback(raw_bytes):
    """尝试多种编码解码，优先使用HTML声明的编码"""
    # 先尝试从HTML中提取charset
    import re
    charset_match = re.search(rb'[Cc][Hh][Aa][Rr][Ss][Ee][Tt]\s*=\s*["\']?([\w-]+)', raw_bytes[:5000])
    if charset_match:
        declared_enc = charset_match.group(1).decode('ascii', errors='ignore').lower()
        try:
            return raw_bytes.decode(declared_enc)
        except:
            pass  # 声明的编码无效，继续尝试其他编码
    
    # 按优先级尝试常见编码
    encodings = ['utf-8', 'gbk', 'gb18030', 'gb2312', 'utf-16', 'latin-1']
    for enc in encodings:
        try:
            return raw_bytes.decode(enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
    
    return raw_bytes.decode('utf-8', errors='replace')

def extract_text_from_mht_to_path(mht_path, output_txt_path):
    """ 
    从 .mht 文件中提取文本并直接保存到指定的 output_txt_path。 
    如果成功返回 output_txt_path，否则返回 None。
    """ 
    try: 
        with open(mht_path, 'rb') as f: 
            msg = email.message_from_binary_file(f)

        html_content = None 
        if msg.is_multipart(): 
            for part in msg.walk(): 
                if part.get_content_type() == 'text/html': 
                    raw_bytes = part.get_payload(decode=True)
                    html_content = decode_with_fallback(raw_bytes)
                    break 
        else: 
            raw_bytes = msg.get_payload(decode=True)
            html_content = decode_with_fallback(raw_bytes)

        if not html_content: 
            print(f"⚠️ 未找到 HTML 内容：{mht_path}")
            return None

        soup = BeautifulSoup(html_content, 'html.parser') 
        text = extract_text_with_bold_brackets(soup)

        # 确保输出目录存在 
        os.makedirs(os.path.dirname(output_txt_path), exist_ok=True)

        with open(output_txt_path, 'w', encoding='utf-8') as f:
            f.write(text) 
        print(f"✅ 成功提取：{mht_path} → {output_txt_path}") 
        return output_txt_path 
    except Exception as e: 
        print(f"❌ 处理失败：{mht_path}\n   错误：{e}")
        return None

# ---------- ZIP 处理（解压并保留结构） ----------

def unzip_all_archives_to_temp(directory):
    """ 
    解压目录下所有 ZIP 文件到临时目录（保留原内部结构）。 
    返回解压后的根目录列表（每个 ZIP 一个目录）。
    """ 
    extracted_dirs = [] 
    for file in os.listdir(directory): 
        if file.lower().endswith('.zip'): 
            zip_path = os.path.join(directory, file) 
            extract_dir_name = os.path.splitext(file)[0] 
            safe_dir_name = clean_filename(extract_dir_name) 
            extract_dir = os.path.join(directory, safe_dir_name)

            try: 
                with zipfile.ZipFile(zip_path, 'r') as zip_ref: 
                    zip_ref.extractall(extract_dir)       # 天然保留 ZipFile 内部目录结构 [22] 
                    extracted_dirs.append(extract_dir) 
                    print(f"✅ 已解压：{file} → {extract_dir}") 
                    # 统计解压后 .mht 文件数量 
                    mht_count = len([f for f in os.listdir(extract_dir) 
                                   if f.lower().endswith(('.mht', '.mhtml'))]) 
                    print(f"   解压目录包含 {mht_count} 个 .mht 文件（含子目录）") 
            except zipfile.BadZipFile: 
                print(f"❌ 文件损坏或不是有效的 ZIP 格式：{file}") 
            except Exception as e: 
                print(f"❌ 解压失败：{file}\n   错误：{e}") 
    return extracted_dirs

def get_all_mht_files(directory): 
    """递归获取目录下所有 .mht/.mhtml 文件""" 
    mht_files = [] 
    for root, dirs, files in os.walk(directory):
        for file in files: 
            if file.lower().endswith(('.mht', '.mhtml')): 
                mht_files.append(os.path.join(root, file)) 
    return mht_files

# ---------- 主控逻辑（统一输出、保留结构） ----------

def batch_convert_mht_to_txt():
    """
    主函数： 
    1. 解压所有 ZIP 压缩包（保留内部目录结构）。 
    2. 所有输出统一写入脚本根目录下的 output 文件夹。 
    3. 输出路径的目录结构 = 压缩包名 + 原始相对路径，完全保留 ZIP 内层级。 
    """ 
    script_dir = os.path.dirname(os.path.abspath(__file__)) 
    output_base = os.path.join(script_dir, "output")          # 统一输出根目录

    print("=" * 60) 
    print("🔍 步骤1：搜索并解压 ZIP 压缩包...") 
    print("=" * 60) 
    extracted_dirs = unzip_all_archives_to_temp(script_dir)

    # ---------- 情形：处理脚本目录下直接存在的 .mht 文件（无 ZIP） ---------- 
    if not extracted_dirs: 
        print("⚠️ 未找到任何 ZIP 压缩包，将搜索脚本目录下的 .mht 文件") 
        mht_files = get_all_mht_files(script_dir) 
        if not mht_files: 
            print("⚠️ 未找到任何 .mht 或 .mhtml 文件")
            return

        print(f"\n🔍 将提取结果保存到统一目录：{output_base}")

        for mht_path in mht_files: 
            # 计算相对于脚本目录的相对路径，保留目录结构 [22] 
            rel_path = os.path.relpath(mht_path, script_dir) 
            # 输出路径：output/rel_path_without_ext.txt 
            out_path = os.path.join(output_base, os.path.splitext(rel_path)[0] + '.txt')

            # 可选：冲突处理（若保留结构后仍可能冲突，实际上路径本身已唯一） 
            # 但为保险，可在文件名中加入数字后缀（此处省略，因为路径已唯一）

            extract_text_from_mht_to_path(mht_path, out_path)

    # ---------- 情形：处理 ZIP 解压后的目录 ---------- 
    else: 
        print(f"\n{'=' * 60}") 
        print("🔍 步骤2：开始处理所有 .mht 文件（保留 ZIP 内结构）...") 
        print("=" * 60)

        total_files = 0 
        success_count = 0

        for extract_dir in extracted_dirs: 
            dir_name = os.path.basename(extract_dir)          # 原压缩包名 
            safe_dir_name = clean_filename(dir_name)

            mht_files = get_all_mht_files(extract_dir)

            if not mht_files: 
                print(f"\n📁 目录 {dir_name} 中没有找到 .mht 文件")
                continue

            print(f"\n📁 处理压缩包：{dir_name}（{len(mht_files)} 个文件）")

            for mht_path in mht_files: 
                total_files += 1 
                # 计算 .mht 文件相对于该压缩包解压根目录的相对路径 [22] 
                rel_path = os.path.relpath(mht_path, extract_dir) 
                # 构造统一输出下的完整路径：output/压缩包名/相对目录/文件名.txt 
                out_path = os.path.join(output_base, safe_dir_name, os.path.splitext(rel_path)[0] + '.txt')

                result = extract_text_from_mht_to_path(mht_path, out_path) 
                if result: 
                    success_count += 1

        print(f"\n{'=' * 60}") 
        print(f"🎉 处理完成！") 
        print(f"   总共找到 {total_files} 个 .mht 文件") 
        print(f"   成功提取 {success_count} 个") 
        print(f"   输出统一保存在：{output_base}") 
        print("=" * 60)

if __name__ == '__main__': 
    batch_convert_mht_to_txt()