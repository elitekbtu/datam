import type { Product } from '../../../entities/product'

export type OutfitAudience = 'women' | 'men'
export const clothingSizes = ['XS', 'S', 'M', 'L', 'XL', 'XXL'] as const
export type ClothingSize = (typeof clothingSizes)[number]
export type DressCode = 'formal' | 'smart_casual' | 'casual'
export interface ChatTurn {
  role: 'user' | 'assistant'
  content: string
}
export interface OutfitRequest {
  prompt: string
  budget: number
  audience: OutfitAudience | null
  history: ChatTurn[]
  size: ClothingSize | null
  shoe_size: number | null
  dress_code: DressCode | null
  wardrobe_item_ids: string[]
}
export interface OutfitItem {
  product: Product
  variant_id: string | null
  price: string
  size_matched: boolean
  reason: string | null
}
export interface OwnedPiece {
  id: string
  name: string
  color: string | null
  image_url: string | null
}
export interface Outfit {
  title: string
  summary: string
  items: OutfitItem[]
  owned: OwnedPiece[]
  total: string
  budget: string
  currency: string
  notes: string[]
}
