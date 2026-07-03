import os
import re
import email
import html
import zipfile
from bs4 import BeautifulSoup

# 定义非法字符正则表达式（Windows文件名不允许的字符）[6](@ref)
INVALID_CHARS_PATTERN = r'[<>:"/\\|?*\x00-\x1F\x7F]'

def clean_filename(filename):
    """
    清洗文件名，去除Windows不允许的特殊字符和控制字符[6](@ref)[8](@ref)
    将非法字符替换为空字符串，并去除首尾空格和点号
    """
    # 替换所有非法字符为空字符串[8](@ref)
    cleaned_name = re.sub(INVALID_CHARS_PATTERN, '', filename)
    # 移除文件名开头和结尾的点号和空格[8](@ref)
    cleaned_name = cleaned_name.strip(' .')
    # 如果文件名为空，使用默认名称
    if not cleaned_name:
        cleaned_name = "untitled"
    return cleaned_name

def extract_text_with_bold_brackets(soup):
    """提取文本并将<b>/<strong>标签内容用【】括起来"""
    for tag in soup.find_all(['b', 'strong']):
        inner_text = tag.get_text()
        new_node = soup.new_string(f"【{inner_text}】")
        tag.replace_with(new_node)
    text = soup.get_text(separator='\n', strip=True)
    text = html.unescape(text)
    # 轻微清理可能由原始 HTML 空白带来的问题
    text = re.sub(r'【\s+', '【', text)
    text = re.sub(r'\s+】', '】', text)
    return text

def extract_text_from_mht(mht_path, output_dir):
    """
    从 .mht 文件中提取文本并保存到指定目录的 .txt 文件
    返回生成的txt文件路径，如果失败则返回None
    """
    try:
        # 获取原始文件名（不含扩展名）
        base_name = os.path.splitext(os.path.basename(mht_path))
        # 清洗文件名，去除非法字符[6](@ref)
        safe_name = clean_filename(base_name)
        
        # 构建输出文件路径
        output_txt_path = os.path.join(output_dir, safe_name + '.txt')
        
        # 处理文件名冲突（如果已存在则添加数字后缀）
        counter = 1
        original_output_path = output_txt_path
        while os.path.exists(output_txt_path):
            name_part = f"{safe_name}_{counter}"
            output_txt_path = os.path.join(output_dir, name_part + '.txt')
            counter += 1
        
        with open(mht_path, 'rb') as f:
            msg = email.message_from_binary_file(f)
        
        html_content = None
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == 'text/html':
                    html_content = part.get_payload(decode=True).decode('utf-8', errors='ignore')
                    break
        else:
            html_content = msg.get_payload(decode=True).decode('utf-8', errors='ignore')
        
        if not html_content:
            print(f"⚠️ 未找到 HTML 内容：{mht_path}")
            return None
        
        soup = BeautifulSoup(html_content, 'html.parser')
        text = extract_text_with_bold_brackets(soup)
        
        # 确保输出目录存在
        os.makedirs(output_dir, exist_ok=True)
        
        with open(output_txt_path, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f"✅ 成功提取：{mht_path} → {output_txt_path}")
        return output_txt_path
    except Exception as e:
        print(f"❌ 处理失败：{mht_path}\n   错误：{e}")
        return None

def unzip_all_archives(directory):
    """
    解压目录下所有ZIP压缩包到以压缩包命名的子目录中
    返回解压后的目录列表
    """
    extracted_dirs = []
    
    for file in os.listdir(directory):
        if file.lower().endswith('.zip'):
            zip_path = os.path.join(directory, file)
            # 以压缩包名创建子目录（不含.zip扩展名）
            extract_dir_name = os.path.splitext(file)
            # 清洗目录名中的非法字符[6](@ref)
            safe_dir_name = clean_filename(extract_dir_name)
            extract_dir = os.path.join(directory, safe_dir_name)
            
            try:
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    # 解压到指定目录
                    zip_ref.extractall(extract_dir)
                    extracted_dirs.append(extract_dir)
                    print(f"✅ 已解压：{file} → {extract_dir}")
                    
                    # 检查解压后是否直接包含.mht文件，或者还有子目录
                    mht_count = len([f for f in os.listdir(extract_dir) 
                                   if f.lower().endswith(('.mht', '.mhtml'))])
                    print(f"   解压目录包含 {mht_count} 个.mht文件")
                    
            except zipfile.BadZipFile:
                print(f"❌ 文件损坏或不是有效的ZIP格式：{file}")
            except Exception as e:
                print(f"❌ 解压失败：{file}\n   错误：{e}")
    
    return extracted_dirs

def get_all_mht_files(directory):
    """递归获取目录下所有.mht/.mhtml文件"""
    mht_files = []
    for root, dirs, files in os.walk(directory):
        for file in files:
            if file.lower().endswith(('.mht', '.mhtml')):
                mht_files.append(os.path.join(root, file))
    return mht_files

def batch_convert_mht_to_txt():
    """
    主函数：
    1. 先解压所有ZIP压缩包到以压缩包命名的子目录
    2. 对每个解压目录，在脚本目录创建对应的输出子目录
    3. 从对应子目录中的.mht文件提取文本
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    
    print("=" * 60)
    print("🔍 步骤1：搜索并解压ZIP压缩包...")
    print("=" * 60)
    extracted_dirs = unzip_all_archives(script_dir)
    
    if not extracted_dirs:
        print("⚠️ 未找到任何ZIP压缩包，将搜索当前目录下的.mht文件")
        # 如果没有压缩包，直接使用脚本目录
        mht_files = get_all_mht_files(script_dir)
        if not mht_files:
            print("⚠️ 未找到任何.mht或.mhtml文件")
            return
        
        # 创建"提取结果"目录
        output_base = os.path.join(script_dir, "提取结果")
        print(f"\n🔍 将提取结果保存到：{output_base}")
        
        for mht_path in mht_files:
            extract_text_from_mht(mht_path, output_base)
    else:
        print(f"\n{'=' * 60}")
        print("🔍 步骤2：开始处理所有.mht文件...")
        print("=" * 60)
        
        total_files = 0
        success_count = 0
        
        for extract_dir in extracted_dirs:
            # 获取压缩包目录名（即输出子目录名）
            dir_name = os.path.basename(extract_dir)
            # 清洗目录名中的非法字符[6](@ref)
            safe_dir_name = clean_filename(dir_name)
            
            # 在脚本目录创建对应的输出子目录
            output_dir = os.path.join(script_dir, safe_dir_name)
            
            # 搜索该解压目录下的所有.mht文件
            mht_files = get_all_mht_files(extract_dir)
            
            if mht_files:
                print(f"\n📁 处理目录：{dir_name} ({len(mht_files)} 个文件)")
                print(f"   输出目录：{output_dir}")
                
                for mht_path in mht_files:
                    total_files += 1
                    result = extract_text_from_mht(mht_path, output_dir)
                    if result:
                        success_count += 1
            else:
                print(f"\n📁 目录 {dir_name} 中没有找到.mht文件")
        
        print(f"\n{'=' * 60}")
        print(f"🎉 处理完成！")
        print(f"   总共找到 {total_files} 个.mht文件")
        print(f"   成功提取 {success_count} 个")
        print(f"   输出保存在脚本目录下的各个子目录中")
        print("=" * 60)

if __name__ == '__main__':
    batch_convert_mht_to_txt()
