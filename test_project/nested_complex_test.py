"""测试高复杂度嵌套函数"""

def outer_with_high_complexity(x, y, z, a, b, c):
    """外层函数 - 复杂度应该只计算自己的分支"""
    result = 0
    if x > 0:
        if y > 0:
            if z > 0:
                result = 1
            else:
                result = 2
        else:
            result = 3
    elif x < 0:
        if y < 0:
            result = 4
        else:
            result = 5
    else:
        result = 6

    for i in range(10):
        if i % 2 == 0:
            result += 1
        else:
            result -= 1

    def inner_high_complex(p, q, r):
        """内层高复杂度函数 - 应该独立计算"""
        res = 0
        if p > 0:
            if q > 0:
                if r > 0:
                    res = 1
                else:
                    res = 2
            else:
                res = 3
        elif p < 0:
            if q < 0:
                res = 4
            else:
                res = 5
        else:
            res = 6

        for j in range(5):
            if j > 2:
                res += 1
            else:
                res -= 1

        while res < 50:
            res *= 2
            if res > 30:
                break

        return res

    result += inner_high_complex(x, y, z)
    return result
