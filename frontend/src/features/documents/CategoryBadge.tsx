import { categoryLabel } from './documentModel'
import './CategoryBadge.css'

export function CategoryBadge({ category, label }: { category: string | null; label?: string }) {
  return (
    <span className="category-badge" data-category={category ?? 'unclassified'}>
      {label ?? categoryLabel(category)}
    </span>
  )
}
