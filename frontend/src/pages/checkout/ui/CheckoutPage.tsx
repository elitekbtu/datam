import { useRef } from 'react'
import type { FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { cartApi } from '../../../entities/cart'
import { orderApi } from '../../../entities/order'
import type { OrderPayload } from '../../../entities/order'
import { userApi } from '../../../entities/user'
import { money } from '../../../shared/lib/format'
import { Button } from '../../../shared/ui/Button'
import { EmptyState, ErrorState, Loading } from '../../../shared/ui/States'

export function CheckoutPage() {
  const client = useQueryClient()
  const navigate = useNavigate()
  const key = useRef(crypto.randomUUID())
  const user = useQuery({ queryKey: ['user'], queryFn: userApi.session, retry: false })
  const cart = useQuery({
    queryKey: ['cart'],
    queryFn: cartApi.read,
    enabled: !user.isPending && Boolean(user.data),
  })
  const mutation = useMutation({
    mutationFn: (payload: OrderPayload) => orderApi.place(payload, key.current),
    onSuccess: async (order) => {
      client.setQueryData(['order', order.id], order)
      await Promise.all([
        client.invalidateQueries({ queryKey: ['cart'] }),
        client.invalidateQueries({ queryKey: ['orders'] }),
      ])
      navigate(`/orders/${order.id}/confirmed`, { replace: true })
    },
  })
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    mutation.mutate({
      full_name: String(data.get('full_name')).trim(),
      phone: String(data.get('phone')).trim(),
      city: String(data.get('city')).trim(),
      address: String(data.get('address')).trim(),
      postal_code: String(data.get('postal_code')).trim() || null,
      note: String(data.get('note')).trim() || null,
    })
  }
  if (user.isPending || cart.isPending) return <Loading />
  if (user.error) return <ErrorState error={user.error} retry={() => user.refetch()} />
  if (!user.data) return <Navigate to="/login?returnTo=%2Fcheckout" replace />
  if (cart.error) return <ErrorState error={cart.error} retry={() => cart.refetch()} />
  if (!cart.data?.items.length)
    return (
      <div className="page-container pt-9">
        <h1 className="display-title">Оформление заказа</h1>
        <EmptyState title="Корзина пуста" body="Сначала выберите вещи для заказа." />
      </div>
    )
  if (cart.data.items.some((item) => !item.available))
    return (
      <div className="page-container pt-9">
        <h1 className="display-title">Оформление заказа</h1>
        <p className="mt-6 text-sm text-red-700">
          Наличие товаров изменилось. Проверьте корзину перед заказом.
        </p>
        <Link to="/cart" className="mt-5 inline-block underline">
          Вернуться в корзину
        </Link>
      </div>
    )
  return (
    <div className="page-container pt-9">
      <div className="mb-6 text-xs text-muted">
        <Link to="/cart" className="link-hover">
          Корзина
        </Link>{' '}
        / Оформление заказа
      </div>
      <h1 className="display-title">Оформление заказа</h1>
      <p className="mt-4 text-sm text-muted">
        Заполните данные, чтобы мы могли связаться с вами и доставить заказ.
      </p>
      <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(0,1fr)_370px]">
        <form id="checkout-form" onSubmit={submit} className="max-w-[710px]">
          <section>
            <h2 className="mb-6 text-xl font-medium">1. Контактные данные</h2>
            <div className="grid gap-5 sm:grid-cols-2">
              <label>
                <span className="field-label">ФИО *</span>
                <input
                  name="full_name"
                  className="field"
                  required
                  minLength={2}
                  maxLength={128}
                  defaultValue={user.data?.full_name || ''}
                  autoComplete="name"
                  placeholder="Ваше имя"
                />
              </label>
              <label>
                <span className="field-label">Номер телефона *</span>
                <input
                  name="phone"
                  className="field"
                  required
                  type="tel"
                  minLength={7}
                  maxLength={32}
                  autoComplete="tel"
                  placeholder="+7 ..."
                />
              </label>
            </div>
          </section>
          <section className="mt-9 border-t border-line pt-8">
            <h2 className="mb-6 text-xl font-medium">2. Адрес доставки</h2>
            <div className="grid gap-5 sm:grid-cols-2">
              <label className="sm:col-span-2">
                <span className="field-label">Адрес *</span>
                <input
                  name="address"
                  className="field"
                  required
                  minLength={5}
                  maxLength={255}
                  autoComplete="street-address"
                  placeholder="Улица, дом, квартира"
                />
              </label>
              <label>
                <span className="field-label">Город *</span>
                <input
                  name="city"
                  className="field"
                  required
                  minLength={2}
                  maxLength={128}
                  autoComplete="address-level2"
                  placeholder="Алматы"
                />
              </label>
              <label>
                <span className="field-label">Индекс</span>
                <input
                  name="postal_code"
                  className="field"
                  maxLength={16}
                  autoComplete="postal-code"
                  placeholder="Необязательно"
                />
              </label>
              <label className="sm:col-span-2">
                <span className="field-label">Комментарий к заказу</span>
                <textarea
                  name="note"
                  rows={4}
                  maxLength={1000}
                  className="w-full resize-y rounded-xl border border-line p-4 text-sm outline-none focus:border-ink"
                  placeholder="Необязательно"
                />
              </label>
            </div>
          </section>
          <section className="mt-9 border-t border-line pt-8">
            <h2 className="mb-5 text-xl font-medium">3. Способ оплаты</h2>
            <div className="flex items-center gap-3 rounded-xl border border-line p-4 text-sm">
              <span className="h-4 w-4 rounded-full border-[5px] border-ink" />
              При получении
            </div>
          </section>
          {mutation.isError && (
            <p role="alert" className="mt-6 text-sm text-red-700">
              {mutation.error.message}
            </p>
          )}
        </form>
        <aside className="h-fit rounded-3xl bg-mist p-6 sm:p-8 lg:sticky lg:top-24">
          <h2 className="font-display text-2xl">Ваш заказ</h2>
          <div className="mt-6 space-y-4">
            {cart.data.items.map((item) => (
              <div key={item.id} className="flex gap-3 text-xs">
                <div className="h-20 w-16 shrink-0 bg-white">
                  {item.image_url && (
                    <img src={item.image_url} alt="" className="h-full w-full object-cover" />
                  )}
                </div>
                <div className="flex-1">
                  <p>{item.name}</p>
                  <p className="mt-1 text-muted">
                    {item.options.size ? `Размер ${item.options.size} · ` : ''}
                    {item.quantity} шт.
                  </p>
                </div>
                <strong className="font-medium">{money(item.total)}</strong>
              </div>
            ))}
          </div>
          <div className="my-6 flex justify-between border-t border-line pt-5 text-base font-medium">
            <span>Итого</span>
            <span>{money(cart.data.total)}</span>
          </div>
          <p className="mb-5 text-xs text-muted">Доставка бесплатно · оплата при получении</p>
          <Button full form="checkout-form" type="submit" disabled={mutation.isPending}>
            {mutation.isPending ? 'Подтверждаем...' : 'Подтвердить заказ →'}
          </Button>
        </aside>
      </div>
    </div>
  )
}
