import { Component, Input } from '@angular/core';
import { CommonModule } from '@angular/common';
import { DiffRow, DiffStats } from '../../models/api.models';

@Component({
  selector: 'app-diff-viewer',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="diff-box">
      <div class="diff-toolbar">
        <div class="flex-row">
          <span class="diff-title">{{ title || 'Comparaison de configuration' }}</span>
          @if (stats) {
            <span class="diff-stat-add">+{{ stats.added }}</span>
            <span class="diff-stat-del">-{{ stats.removed }}</span>
            @if (!stats.has_changes) {
              <span class="label label-success" style="margin:0;">Aucune différence</span>
            }
          }
        </div>
        <div class="btn-group btn-sm">
          <button
            type="button"
            class="btn"
            [class.btn-primary]="viewMode === 'side-by-side'"
            (click)="viewMode = 'side-by-side'"
          >
            Côte à côte
          </button>
          <button
            type="button"
            class="btn"
            [class.btn-primary]="viewMode === 'unified'"
            (click)="viewMode = 'unified'"
          >
            Unifié
          </button>
        </div>
      </div>

      @if (stats && !stats.has_changes && !unifiedDiff) {
        <div class="diff-empty">La configuration proposée est identique à la configuration active (running-config).</div>
      } @else if (viewMode === 'side-by-side' && rows.length > 0) {
        <div class="diff-scroll">
          <table class="diff-table">
            <thead>
              <tr>
                <th class="num-col">#</th>
                <th class="code-col">{{ leftLabel }}</th>
                <th class="num-col">#</th>
                <th class="code-col">{{ rightLabel }}</th>
              </tr>
            </thead>
            <tbody>
              @for (row of rows; track $index) {
                <tr>
                  <td class="num-col" [ngClass]="leftNumClass(row.type)">{{ row.left_num ?? '' }}</td>
                  <td class="code-col" [ngClass]="leftCodeClass(row.type)"><pre>{{ row.left_text }}</pre></td>
                  <td class="num-col" [ngClass]="rightNumClass(row.type)">{{ row.right_num ?? '' }}</td>
                  <td class="code-col" [ngClass]="rightCodeClass(row.type)"><pre>{{ row.right_text }}</pre></td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      } @else {
        <div class="diff-scroll unified-pane">
          @for (line of unifiedLines; track $index) {
            <div class="unified-line" [ngClass]="unifiedLineClass(line)">
              <pre>{{ line }}</pre>
            </div>
          }
        </div>
      }
    </div>
  `,
  styles: [`
    .diff-box {
      border: 1px solid #d2dce3;
      border-radius: 4px;
      background: #fff;
      overflow: hidden;
    }
    .diff-toolbar {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
      flex-wrap: wrap;
      padding: 0.5rem 0.75rem;
      background: #f1f5f9;
      border-bottom: 1px solid #d2dce3;
    }
    .diff-title {
      font-weight: 600;
      font-size: 0.78rem;
      color: #1e293b;
    }
    .diff-scroll {
      max-height: 440px;
      overflow: auto;
    }
    .diff-table {
      width: 100%;
      border-collapse: collapse;
      font-family: var(--ncm-mono);
      font-size: 0.72rem;
      line-height: 1.45;
      table-layout: fixed;
    }
    .diff-table thead th {
      position: sticky;
      top: 0;
      background: #e2e8f0;
      color: #334155;
      text-align: left;
      padding: 0.35rem 0.5rem;
      border-bottom: 1px solid #cbd5e1;
      font-weight: 600;
      z-index: 1;
    }
    .diff-table th.num-col,
    .diff-table td.num-col {
      width: 44px;
      text-align: right;
      padding: 0.1rem 0.4rem;
      color: #64748b;
      background: #f8fafc;
      user-select: none;
      border-right: 1px solid #e2e8f0;
      vertical-align: top;
    }
    .diff-table td.code-col {
      width: calc(50% - 44px);
      padding: 0.1rem 0.5rem;
      border-right: 1px solid #e2e8f0;
      vertical-align: top;
      overflow-x: hidden;
    }
    .diff-table td.code-col pre {
      margin: 0;
      font-family: inherit;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .cell-del { background: #fdecec !important; color: #7f1d1d !important; }
    .num-del { background: #f9d1d1 !important; color: #7f1d1d !important; }
    .cell-add { background: #e6f6ec !important; color: #14532d !important; }
    .num-add { background: #cdebd8 !important; color: #14532d !important; }
    .unified-pane {
      font-family: var(--ncm-mono);
      font-size: 0.72rem;
      line-height: 1.45;
    }
    .unified-line {
      padding: 0.08rem 0.75rem;
    }
    .unified-line pre {
      margin: 0;
      font-family: inherit;
      white-space: pre-wrap;
    }
    .u-add { background: #e6f6ec; color: #14532d; }
    .u-del { background: #fdecec; color: #7f1d1d; }
    .u-hunk { background: #e0f2fe; color: #0369a1; font-weight: 600; }
    .u-meta { background: #f1f5f9; color: #475569; font-weight: 600; }
    .diff-empty {
      padding: 1.25rem;
      text-align: center;
      color: #166534;
      background: #f0fdf4;
      font-size: 0.78rem;
    }
  `],
})
export class DiffViewerComponent {
  @Input() title = '';
  @Input() leftLabel = 'Running Config (Actuelle)';
  @Input() rightLabel = 'Configlet (Proposée)';
  @Input() unifiedDiff = '';
  @Input() rows: DiffRow[] = [];
  @Input() stats: DiffStats | null = null;
  @Input() viewMode: 'side-by-side' | 'unified' = 'side-by-side';

  get unifiedLines(): string[] {
    return this.unifiedDiff ? this.unifiedDiff.split('\n') : [];
  }

  leftNumClass(type: DiffRow['type']): string {
    return type === 'delete' || type === 'replace' ? 'num-del' : '';
  }

  leftCodeClass(type: DiffRow['type']): string {
    return type === 'delete' || type === 'replace' ? 'cell-del' : '';
  }

  rightNumClass(type: DiffRow['type']): string {
    return type === 'insert' || type === 'replace' ? 'num-add' : '';
  }

  rightCodeClass(type: DiffRow['type']): string {
    return type === 'insert' || type === 'replace' ? 'cell-add' : '';
  }

  unifiedLineClass(line: string): string {
    if (line.startsWith('+++') || line.startsWith('---')) return 'u-meta';
    if (line.startsWith('@@')) return 'u-hunk';
    if (line.startsWith('+')) return 'u-add';
    if (line.startsWith('-')) return 'u-del';
    return '';
  }
}
