import { Link, useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { adminApi } from '../../../features/admin'
import type { Product } from '../../../entities/product'
import { date, money } from '../../../shared/lib/format'
import { ErrorState, Loading } from '../../../shared/ui/States'
import { ConfirmButton, FormError, PageHeading, Pagination, SearchField } from './AdminParts'

const limit = 20

type ProductRowProps = { product: Product; deleting: boolean; onDelete: () => void }

function ProductRow({ product, deleting, onDelete }: ProductRowProps) {
  const image = product.images[0]
  return (
    <tr>
      <td className="py-3 pr-3">
        <Link to={`/admin/products/${product.id}`} className="flex items-center gap-3 hover:underline">
          <div className="h-12 w-10 shrink-0 rounded-lg bg-mist">
            {image && <img src={image.url} alt="" className="h-full w-full object-cover" />}
          </div>
          <span>
            <strong className="block font-medium">{product.name}</strong>
            <span className="mt-1 block text-muted">{product.sku}</span>
          </span>
        </Link>
      </td>
      <td className="whitespace-nowrap px-3 py-3">{money(product.price)}</td>
      <td className="px-3 py-3">{product.total_stock}</td>
      <td className="px-3 py-3">{product.is_active ? 'Активен' : 'Скрыт'}</td>
      <td className="whitespace-nowrap px-3 py-3 text-muted">{date(product.created_at)}</td>
      <td className="py-3 pl-3 text-right">
        <ConfirmButton label="Удалить" disabled={deleting} onConfirm={onDelete} />
      </td>
    </tr>
  )
}

export function AdminProductsPage() {
  const [params, setParams] = useSearchParams()
  const client = useQueryClient()
  const offset = Math.max(0, Number(params.get('offset')) || 0)
  const search = params.get('search') || ''
  const status = params.get('status') || ''

  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  if (search) query.set('search', search)
  if (status) query.set('is_active', status)

  const products = useQuery({
    queryKey: ['admin', 'products', query.toString()],
    queryFn: () => adminApi.products(query),
  })
  const remove = useMutation({
    mutationFn: adminApi.deleteProduct,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['admin'] })
      void client.invalidateQueries({ queryKey: ['products'] })
    },
  })

  // A new filter starts from the first page.
  function change(name: string, value: string) {
    const next = new URLSearchParams(params)
    if (value) next.set(name, value)
    else next.delete(name)
    next.delete('offset')
    setParams(next)
  }

  function goTo(value: number) {
    const next = new URLSearchParams(params)
    next.set('offset', String(value))
    setParams(next)
  }

  const addButton = (
    <Link
      to="/admin/products/new"
      className="inline-flex min-h-11 items-center gap-2 rounded-full bg-ink px-5 text-sm text-white"
    >
      <Plus size={17} />
      Добавить товар
    </Link>
  )

  return (
    <section>
      <PageHeading title="Товары" action={addButton} />
      <div className="mb-6 flex flex-wrap gap-3">
        <SearchField
          label="Поиск товаров"
          placeholder="Название, описание или артикул"
          value={search}
          onChange={(value) => change('search', value)}
          className="relative min-w-[220px] flex-1"
        />
        <label>
          <span className="sr-only">Статус товара</span>
          <select
            className="field min-w-[150px]"
            value={status}
            onChange={(event) => change('status', event.target.value)}
          >
            <option value="">Все статусы</option>
            <option value="true">Активные</option>
            <option value="false">Скрытые</option>
          </select>
        </label>
      </div>

      {products.isPending ? (
        <Loading />
      ) : products.error ? (
        <ErrorState error={products.error} retry={() => products.refetch()} />
      ) : (
        <>
          <div className="overflow-x-auto border-y border-line">
            <table className="w-full min-w-[690px] text-left text-xs">
              <thead className="text-muted">
                <tr className="border-b border-line">
                  <th className="py-3 pr-3 font-normal">Товар</th>
                  <th className="px-3 py-3 font-normal">Цена</th>
                  <th className="px-3 py-3 font-normal">Остаток</th>
                  <th className="px-3 py-3 font-normal">Статус</th>
                  <th className="px-3 py-3 font-normal">Создан</th>
                  <th className="py-3 pl-3 text-right font-normal">Действия</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {products.data?.items.map((product) => (
                  <ProductRow
                    key={product.id}
                    product={product}
                    deleting={remove.isPending}
                    onDelete={() => remove.mutate(product.id)}
                  />
                ))}
              </tbody>
            </table>
            {!products.data?.items.length && (
              <p className="py-12 text-center text-sm text-muted">Товары не найдены.</p>
            )}
          </div>
          <Pagination total={products.data?.total ?? 0} offset={offset} limit={limit} onChange={goTo} />
        </>
      )}
      <FormError error={remove.error} />
    </section>
  )
}
