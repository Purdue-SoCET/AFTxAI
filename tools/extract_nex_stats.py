#!/usr/bin/env python3

import os
import json
import csv
import glob
from collections import defaultdict

def categorize_session(title):
    title_lower = title.lower()
    
    # Determine Phase
    if any(w in title_lower for w in ['plan', 'spec', 'arch', 'req']):
        phase = 'Planning'
    elif any(w in title_lower for w in ['top', 'integrat']):
        phase = 'Integration'
    elif any(w in title_lower for w in ['verif', 'tb', 'testbench', 'regress', 'cov', 'uvm']):
        phase = 'Verification'
    elif any(w in title_lower for w in ['rtl', 'design', 'synth', 'impl']):
        phase = 'Design'
    else:
        phase = 'Miscellaneous'
        
    # Determine Block
    peripherals = [
        'digital_io_mux', 'dma', 'ff_ram', 'gpio', 'i2c', 
        'interrupt_controller', 'clint', 'plic', 'pwm', 'spi', 
        'sram_controller', 'timer', 'uart'
    ]
    
    block = 'Miscellaneous'
    for p in peripherals:
        if p in title_lower:
            block = p
            break
            
    if block == 'Miscellaneous':
        if 'top' in title_lower or 'soc' in title_lower:
            block = 'top_level'
        elif any(b in title_lower for b in ['ahb', 'apb', 'bus', 'bridge', 'generic']):
            block = 'bus'
        elif 'riscv' in title_lower or 'core' in title_lower:
            block = 'riscv'
        elif '-' in title_lower:
            potential_block = title_lower.split('-')[0].strip()
            if len(potential_block) > 0 and len(potential_block) < 20:
                block = f"other_{potential_block}"
            
    return phase, block

def extract_stats():
    # Find all session files in ~/.nex/sessions/
    sessions_dir = os.path.expanduser("~/.nex/sessions")
    session_files = glob.glob(os.path.join(sessions_dir, "*.json"))
    
    if not session_files:
        print(f"No session files found in {sessions_dir}")
        return

    all_stats = []
    stat_keys = set()
    
    for file_path in session_files:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
            # Basic session info
            title = data.get("title", "")
            phase, block = categorize_session(title)
            
            session_info = {
                "id": data.get("id", ""),
                "title": title,
                "created_at": data.get("created_at", ""),
                "phase": phase,
                "block": block
            }
            
            # Extract stats block if it exists
            stats = data.get("stats", {})
            for key, value in stats.items():
                session_info[key] = value
                stat_keys.add(key)
                
            all_stats.append(session_info)
            
        except json.JSONDecodeError:
            print(f"Warning: Skipping corrupted session file: {os.path.basename(file_path)}")
        except Exception as e:
            print(f"Error reading {os.path.basename(file_path)}: {e}")

    if not all_stats:
        print("No valid session data extracted.")
        return

    # Prepare CSV headers
    base_headers = ["id", "created_at", "title", "phase", "block"]
    dynamic_headers = sorted(list(stat_keys))
    headers = base_headers + [k for k in dynamic_headers if k not in base_headers]
    
    csv_file = "nex_session_stats.csv"
    
    # 1. Write raw data to CSV
    try:
        with open(csv_file, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=headers)
            writer.writeheader()
            # Sort chronologically by created_at
            for row in sorted(all_stats, key=lambda x: x["created_at"]):
                writer.writerow(row)
        print(f"Successfully extracted stats for {len(all_stats)} sessions to {csv_file}")
    except Exception as e:
        print(f"Error writing to {csv_file}: {e}")

    # 2. Calculate totals for numeric columns
    totals = defaultdict(float)
    
    group_totals = {
        'Phase': defaultdict(lambda: defaultdict(float)),
        'Block': defaultdict(lambda: defaultdict(float))
    }
    
    sum_keys = [
        "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens",
        "prompts_sent", "tool_calls", "successful_tool_calls", 
        "wall_time_seconds", "answer_time_seconds"
    ]
    
    for row in all_stats:
        phase = row["phase"]
        block = row["block"]
        
        group_totals['Phase'][phase]['_count'] += 1
        group_totals['Block'][block]['_count'] += 1
        
        for key in sum_keys:
            val = row.get(key, 0)
            if isinstance(val, (int, float)):
                totals[key] += val
                group_totals['Phase'][phase][key] += val
                group_totals['Block'][block][key] += val

    md_file = "nex_session_totals.md"
    
    def format_number(val):
        if isinstance(val, float):
            return f"{val:,.1f}"
        return f"{val:,}"

    def write_group_table(mdfile, group_name, group_dict):
        mdfile.write(f"## Totals by {group_name}\n\n")
        
        headers = [group_name, "Sessions"] + [k.replace("_", " ").title() for k in sum_keys]
        mdfile.write("| " + " | ".join(headers) + " |\n")
        mdfile.write("|" + "|".join(["---"] * len(headers)) + "|\n")
        
        keys = sorted(list(group_dict.keys()))
        if 'Miscellaneous' in keys:
            keys.remove('Miscellaneous')
            keys.append('Miscellaneous')
            
        for k in keys:
            stats = group_dict[k]
            # Format row title nicely
            if k == 'top_level': row_title = 'Top Level'
            elif k == 'bus': row_title = 'Bus'
            elif k == 'riscv': row_title = 'RISC-V'
            elif k.startswith('other_'): row_title = f"Other: {k[6:].title()}"
            elif k in ['clint', 'plic', 'pwm', 'spi', 'uart', 'i2c', 'dma']: row_title = k.upper()
            else: row_title = k.replace("_", " ").title()
                
            row = [row_title, str(int(stats['_count']))]
            for sk in sum_keys:
                row.append(format_number(stats[sk]))
            mdfile.write("| " + " | ".join(row) + " |\n")
        mdfile.write("\n")

    # 3. Write summary to Markdown
    try:
        with open(md_file, 'w', encoding='utf-8') as mdfile:
            mdfile.write("# NEX Session Totals\n\n")
            mdfile.write(f"**Total Sessions Analyzed:** {len(all_stats)}\n\n")
            
            mdfile.write("## Overall Totals\n\n")
            mdfile.write("| Metric | Total |\n")
            mdfile.write("|---|---|\n")
            
            for key in sum_keys:
                val = totals[key]
                nice_key = key.replace("_", " ").title()
                mdfile.write(f"| {nice_key} | {format_number(val)} |\n")
            mdfile.write("\n")
            
            write_group_table(mdfile, 'Phase', group_totals['Phase'])
            write_group_table(mdfile, 'Block', group_totals['Block'])
                
        print(f"Successfully wrote totals to {md_file}")
    except Exception as e:
        print(f"Error writing to {md_file}: {e}")

if __name__ == "__main__":
    extract_stats()
