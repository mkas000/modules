#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
表格结构修复器模块
用于修复HTML表格的结构问题，如合并单元格的错误等
"""

from typing import Dict, List
from bs4 import BeautifulSoup


class TableStructureFixer:
    """表格结构修复器"""
    
    def __init__(self):
        self.debug = False  # 在生产环境中关闭调试
    
    def fix_table_structure(self, html_content: str) -> str:
        """修复表格结构的主方法"""
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            table = soup.find('table')
            
            if not table:
                return html_content
            
            # 分析表格结构
            structure = self._analyze_current_structure(table)
            
            # 修复表格结构
            fixed_structure = self._fix_structure_issues(structure)
            
            # 重建HTML表格
            fixed_html = self._rebuild_table_html(fixed_structure, table.attrs)
            
            return fixed_html
            
        except Exception as e:
            if self.debug:
                print(f"修复表格结构失败: {e}")
            return html_content
    
    def _analyze_current_structure(self, table) -> Dict:
        """分析当前表格结构"""
        rows = table.find_all('tr')
        structure = {
            'rows': [],
            'max_logical_cols': 0,
            'issues': []
        }
        
        for row_idx, row in enumerate(rows):
            cells = row.find_all(['td', 'th'])
            row_info = {
                'row_idx': row_idx,
                'cells': [],
                'logical_width': 0
            }
            
            logical_col = 0
            for cell_idx, cell in enumerate(cells):
                colspan = int(cell.get('colspan', 1))
                rowspan = int(cell.get('rowspan', 1))
                text = cell.get_text(strip=True)
                
                cell_info = {
                    'cell_idx': cell_idx,
                    'logical_col': logical_col,
                    'colspan': colspan,
                    'rowspan': rowspan,
                    'text': text,
                    'is_empty': not text
                }
                
                row_info['cells'].append(cell_info)
                logical_col += colspan
            
            row_info['logical_width'] = logical_col
            structure['rows'].append(row_info)
            structure['max_logical_cols'] = max(structure['max_logical_cols'], logical_col)
        
        return structure
    
    def _fix_structure_issues(self, structure: Dict) -> Dict:
        """修复结构问题"""
        # 构建正确的网格
        grid = self._build_occupation_grid(structure)
        
        # 填补缺失的单元格
        for row_idx, row in enumerate(grid):
            for col_idx, cell in enumerate(row):
                if cell is None:
                    grid[row_idx][col_idx] = {
                        'source_row': row_idx,
                        'source_col': col_idx,
                        'text': '',
                        'is_main': True,
                        'colspan': 1,
                        'rowspan': 1
                    }
        
        # 重新构建结构信息
        fixed_structure = {
            'grid': grid,
            'rows': len(grid),
            'cols': len(grid[0]) if grid else 0,
            'max_logical_cols': structure['max_logical_cols']
        }
        
        return fixed_structure
    
    def _build_occupation_grid(self, structure: Dict) -> List[List]:
        """构建单元格占用网格"""
        rows = len(structure['rows'])
        cols = structure['max_logical_cols']
        grid = [[None for _ in range(cols)] for _ in range(rows)]
        
        for row_info in structure['rows']:
            row_idx = row_info['row_idx']
            logical_col = 0
            
            for cell_info in row_info['cells']:
                # 找到下一个空位置
                while logical_col < cols and grid[row_idx][logical_col] is not None:
                    logical_col += 1
                
                if logical_col >= cols:
                    break
                
                colspan = cell_info['colspan']
                rowspan = cell_info['rowspan']
                
                # 标记占用的位置
                for r in range(row_idx, min(row_idx + rowspan, rows)):
                    for c in range(logical_col, min(logical_col + colspan, cols)):
                        grid[r][c] = {
                            'source_row': row_idx,
                            'source_col': logical_col,
                            'text': cell_info['text'] if r == row_idx and c == logical_col else '',
                            'is_main': r == row_idx and c == logical_col,
                            'colspan': colspan if r == row_idx and c == logical_col else 1,
                            'rowspan': rowspan if r == row_idx and c == logical_col else 1
                        }
                
                logical_col += colspan
        
        return grid
    
    def _rebuild_table_html(self, structure: Dict, table_attrs: Dict) -> str:
        """重建表格HTML"""
        grid = structure['grid']
        
        # 构建表格属性
        attrs_str = ''
        for key, value in table_attrs.items():
            attrs_str += f' {key}="{value}"'
        
        html_parts = [f'<table{attrs_str}>']
        
        for row_idx, row in enumerate(grid):
            html_parts.append('<tr>')
            
            for col_idx, cell in enumerate(row):
                if cell and cell.get('is_main', False):
                    # 构建单元格属性
                    attrs = []
                    if cell.get('colspan', 1) > 1:
                        attrs.append(f'colspan="{cell["colspan"]}"')
                    if cell.get('rowspan', 1) > 1:
                        attrs.append(f'rowspan="{cell["rowspan"]}"')
                    
                    attrs_str = ' ' + ' '.join(attrs) if attrs else ''
                    
                    # 处理换行符
                    text = cell.get('text', '')
                    if '<br>' in text or '\n' in text:
                        text = text.replace('\n', '<br>')
                    
                    html_parts.append(f'<td{attrs_str}>{text}</td>')
            
            html_parts.append('</tr>')
        
        html_parts.append('</table>')
        
        return ''.join(html_parts)


if __name__ == '__main__':
    print("表格结构修复器模块加载成功")
